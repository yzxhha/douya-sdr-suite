# -*- coding: utf-8 -*-
"""应用控制器：把设备、DSP、解码、录制串成一条后台流水线。

设计要点：
- 采集与处理全部在后台线程，UI 只通过队列拿结果（线程安全）；
- 设备断开会触发事件，控制器负责重连，不让异常冒泡到界面；
- 所有硬件句柄在 stop() / close() 中统一释放。
"""

import os
import queue
import threading
import time

import numpy as np

from dsp处理.demodulator import Demodulator
from dsp处理.fft_engine import SpectrumEngine
from dsp处理.noise_reduction import NoiseReducer
from 录音回放.iq_recorder import IQRecorder
from dsp处理 import agc as agc_mod
from 录音回放.recorder import AudioRecorder
from sdr驱动 import device_scanner
from sdr驱动.device_manager import DeviceManager, StreamWorker
from 解码器.acars_decoder import ACARSDecoder
from 解码器.aprs_decoder import APRSDecoder
from 解码器.pocsag_decoder import POCSAGDecoder
from 音频增强.audio_eq import AudioEnhancer
from 通用 import paths
from 通用.logger import get

BLOCK_SIZE = 8192


class AppController:
    """应用核心控制器。"""

    def __init__(self, config, frame_queue=None, status_queue=None,
                 decoder_queue=None, alert_queue=None):
        self.config = config
        self.log = get("controller")
        self.frame_queue = frame_queue if frame_queue is not None else queue.Queue(maxsize=4)
        self.status_queue = status_queue if status_queue is not None else queue.Queue(maxsize=64)
        self.decoder_queue = decoder_queue if decoder_queue is not None else queue.Queue(maxsize=256)
        self.alert_queue = alert_queue if alert_queue is not None else queue.Queue(maxsize=32)

        self.spectrum = SpectrumEngine()
        self.demod = Demodulator()
        self.enhancer = AudioEnhancer()
        self.nr = NoiseReducer("off")
        self.devices = DeviceManager(config, on_event=self._on_device_event)
        self.worker = None
        self.sink = None
        self.recorder = None
        self.iq_recorder = None
        self._thread = None
        self._running = threading.Event()
        self._lock = threading.RLock()
        self._current_freq = 100e6
        self._last_level = -140.0
        self._threshold = None
        self._threshold_arm = True
        self.decoders = {}
        self.decoder_enabled = {"APRS": False, "ACARS": False, "POCSAG": False}
        self._apply_config()

    # ------------------------------------------------------------ 配置
    def _apply_config(self):
        """把配置文件里的频谱 / 解调 / 音频参数装载到引擎。"""
        cfg = self.config
        self.spectrum.set_fft_size(int(cfg.get("spectrum.fft_size", 2048) or 2048))
        self.spectrum.set_window(cfg.get("spectrum.window", "hann"))
        self.spectrum.set_averaging(cfg.get("spectrum.averaging", "exponential"))
        self.spectrum.set_ref_offset(float(cfg.get("spectrum.ref_offset", 0) or 0))
        audio_rate = int(cfg.get("audio.sample_rate", 48000) or 48000)
        self.demod = Demodulator(mode=cfg.get("demod.mode", "WFM"),
                                 sample_rate=2.4e6, audio_rate=audio_rate,
                                 bandwidth=float(cfg.get("demod.bandwidth", 200000) or 200000),
                                 audio_low_pass=float(cfg.get("demod.audio_low_pass", 15000) or 15000),
                                 audio_high_pass=float(cfg.get("demod.audio_high_pass", 80) or 80),
                                 agc_mode=cfg.get("demod.agc", "medium"),
                                 squelch_enabled=bool(cfg.get("demod.squelch_enabled", False)),
                                 squelch_db=float(cfg.get("demod.squelch_db", -80) or -80))
        try:
            if self.sink is None:
                self.sink = AudioSink(rate=audio_rate, device=cfg.get("audio.device") or None)
        except Exception as exc:
            self.log.warning("音频输出不可用: %s", exc)
            self.sink = None

    def apply_config(self, config):
        """设置窗口保存后调用，热更新参数。"""
        self.config = config
        if self.worker is not None:
            return
        self._apply_config()

    # ------------------------------------------------------------ 设备
    def scan(self):
        """扫描可用设备；异常时返回空列表而不是崩溃。"""
        try:
            devices = device_scanner.scan_devices()
        except Exception as exc:
            self.log.error("设备扫描失败: %s", exc)
            return []
        return devices

    def open_device(self, info):
        """打开设备并启动采集线程。"""
        try:
            self.stop()
            src = self.devices.open(info)
            if src is None:
                return False
            sr = float(getattr(src, "sample_rate", 2.4e6) or 2.4e6)
            self.spectrum.set_sample_rate(sr)
            self.demod.sample_rate = sr
            self.worker = StreamWorker(src, block_size=BLOCK_SIZE,
                                       on_error=lambda exc: self._push_status("device_error", str(exc)))
            self.worker.start()
            self.devices.start_monitor()
            self._running.set()
            self._thread = threading.Thread(target=self._loop, name="dsp-loop", daemon=True)
            self._thread.start()
            self._push_status("device", getattr(src, "name", info))
            self.tune(self._current_freq)
            return True
        except Exception as exc:
            self.log.error("打开设备失败: %s", exc)
            self._push_status("device_error", str(exc))
            return False

    def stop(self):
        """停止流水线并释放全部资源。"""
        self._running.clear()
        if self.worker is not None:
            try:
                self.worker.stop()
            except Exception:
                pass
            self.worker = None
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None
        try:
            self.stop_iq_recording()
        except Exception:
            pass
        try:
            self.stop_audio_recording()
        except Exception:
            pass

    def close(self):
        """程序退出前的总清理。"""
        self.stop()
        try:
            self.devices.close()
        except Exception as exc:
            self.log.debug("关闭设备异常: %s", exc)
        if self.sink is not None:
            try:
                self.sink.close()
            except Exception:
                pass
            self.sink = None

    def _on_device_event(self, kind, payload=None):
        self._push_status(kind, str(payload) if payload is not None else "")

    def _push_status(self, kind, text):
        try:
            self.status_queue.put_nowait({"kind": kind, "text": str(text)})
        except queue.Full:
            pass

    # ------------------------------------------------------------ 主循环
    def _loop(self):
        """后台处理循环：取 IQ -> 频谱 -> 解调 -> 解码 -> 输出。"""
        while self._running.is_set():
            if self.worker is None:
                break
            block = self.worker.get_block(timeout=0.2)
            if block is None or len(block) == 0:
                continue
            try:
                self._process(block)
            except Exception as exc:
                self.log.exception("处理数据块失败: %s", exc)
                self._push_status("dsp_error", str(exc))

    def _process(self, block):
        """对一块 IQ 数据做完整处理。"""
        frame = self.spectrum.process(block)
        try:
            self.frame_queue.put_nowait(frame)
        except queue.Full:
            try:
                self.frame_queue.get_nowait()
                self.frame_queue.put_nowait(frame)
            except queue.Empty:
                pass
        audio, info = self.demod.demodulate(block, return_info=True)
        level = float(info.get("level_db", -140.0))
        self._last_level = level
        try:
            self.status_queue.put_nowait({"kind": "level", "text": level})
        except queue.Full:
            pass
        self._check_threshold(level)
        if audio is None or len(audio) == 0:
            return
        audio = self._enhance(audio)
        if self.recorder is not None:
            try:
                self.recorder.write(audio)
            except Exception as exc:
                self.log.debug("写入音频失败: %s", exc)
        if self.iq_recorder is not None:
            try:
                self.iq_recorder.write(block)
            except Exception as exc:
                self.log.debug("写入 IQ 失败: %s", exc)
        if self.sink is not None:
            try:
                self.sink.write(audio)
            except Exception as exc:
                self.log.debug("播放失败: %s", exc)
        self._decode_audio(audio)

    def _enhance(self, audio):
        try:
            if self.enhancer.enabled:
                audio = self.enhancer.eq.process(audio)
                audio = self.enhancer.compressor.process(audio)
                audio = self.enhancer.limiter.process(audio)
            if self.nr.mode != "off":
                audio = self.nr.process(audio)
        except Exception as exc:
            self.log.debug("音频增强失败: %s", exc)
        return audio

    # ------------------------------------------------------------ 门限
    def set_threshold(self, dbm):
        """设置电平门限；None 表示取消。"""
        self._threshold = None if dbm is None else float(dbm)
        self._threshold_arm = True

    def _check_threshold(self, level_db):
        """超过门限触发告警，回落后重新武装，避免抖动反复触发。"""
        if self._threshold is None:
            return
        if level_db >= self._threshold and self._threshold_arm:
            self._threshold_arm = False
            try:
                self.alert_queue.put_nowait({"level": level_db, "threshold": self._threshold,
                                             "freq": self._current_freq})
            except queue.Full:
                pass
        elif level_db < self._threshold - 3.0:
            self._threshold_arm = True

    # ------------------------------------------------------------ 调谐与参数
    def tune(self, freq):
        """调谐到指定频率，越界时自动夹到设备范围内。"""
        try:
            freq = float(freq)
        except (TypeError, ValueError):
            return False
        src = self.devices.current
        if src is not None:
            try:
                lo, hi = src.frequency_range()
                freq = min(max(freq, lo), hi)
            except Exception:
                pass
        self._current_freq = freq
        self.spectrum.set_center_freq(freq)
        if src is not None:
            try:
                src.set_center_freq(freq)
            except Exception as exc:
                self.log.warning("设置中心频率失败: %s", exc)
                return False
        return True

    def set_mode(self, mode, bandwidth=None):
        ok = self.demod.set_mode(mode)
        if bandwidth:
            self.demod.set_bandwidth(bandwidth)
        return ok

    def set_bandwidth(self, bw):
        return self.demod.set_bandwidth(bw)

    def set_audio_filters(self, low_pass, high_pass):
        self.demod.set_audio_filters(low_pass, high_pass)

    def set_squelch(self, enabled, db):
        self.demod.set_squelch(enabled, db)

    def set_agc(self, mode):
        """切换 AGC 模式：按新模式重建 AGC 以应用时间常数。"""
        try:
            self.demod.agc = agc_mod.AGC(mode, target=0.4, sample_rate=self.demod.audio_rate)
            return True
        except Exception:
            return False

    def set_noise_reduction(self, mode):
        self.nr.set_mode(mode)
        return True

    def set_notch(self, enabled):
        self.demod.auto_notch = bool(enabled)
        return True

    def set_demod_gain(self, gain):
        self.demod.gain = float(gain)
        return True

    def set_audio_enhance(self, enabled):
        self.enhancer.enabled = bool(enabled)
        return True

    def set_eq_gain(self, index, value):
        return self.enhancer.eq.set_gain(int(index), float(value))

    def set_compressor(self, enabled, threshold_db, ratio):
        self.enhancer.compressor.threshold_db = float(threshold_db)
        self.enhancer.compressor.ratio = float(ratio)
        self.enhancer.enabled = self.enhancer.enabled or bool(enabled)
        return True

    def set_limiter(self, enabled, ceiling_db):
        self.enhancer.limiter.ceiling_db = float(ceiling_db)
        self.enhancer.limiter.enabled = bool(enabled)
        return True

    def set_ppm(self, ppm):
        src = self.devices.current
        if src is None or not hasattr(src, "set_ppm"):
            return False
        try:
            return bool(src.set_ppm(ppm))
        except Exception as exc:
            self.log.warning("设置 PPM 失败: %s", exc)
            return False

    # ------------------------------------------------------------ 缩放与显示
    def span(self):
        """当前可视带宽（Hz）。"""
        return self.spectrum.sample_rate

    def full_span(self):
        src = self.devices.current
        if src is None:
            return (0.0, 6e9)
        try:
            return src.frequency_range()
        except Exception:
            return (0.0, 6e9)

    def show_frame(self, frame, source="iq"):
        """外部（IQ 回放）推入一帧给界面显示。"""
        try:
            self.frame_queue.put_nowait(frame)
        except queue.Full:
            pass

    def level(self):
        return self._last_level

    def receiver_position(self):
        lat = float(self.config.get("receiver.lat", 39.9042) or 39.9042)
        lon = float(self.config.get("receiver.lon", 116.4074) or 116.4074)
        return lat, lon

    # ------------------------------------------------------------ 录制
    def start_audio_recording(self):
        if self.recorder is not None:
            return self.recorder.path()
        self.recorder = AudioRecorder(sample_rate=int(self.demod.audio_rate),
                                      directory=paths.data_dir("recordings"))
        self.recorder.start()
        return self.recorder.path()

    def stop_audio_recording(self):
        if self.recorder is None:
            return None
        path = self.recorder.path()
        try:
            self.recorder.stop()
        finally:
            self.recorder = None
        return path

    def audio_recording(self):
        return self.recorder is not None

    def iq_recording(self):
        return self.iq_recorder is not None

    def start_iq_recording(self):
        if self.iq_recorder is not None:
            return self.iq_recorder.dat_path
        self.iq_recorder = IQRecorder(sample_rate=self.spectrum.sample_rate,
                                      center_freq=self._current_freq,
                                      directory=paths.data_dir("iq"))
        self.iq_recorder.start()
        return self.iq_recorder.dat_path

    def stop_iq_recording(self):
        if self.iq_recorder is None:
            return None
        path = self.iq_recorder.dat_path
        try:
            self.iq_recorder.stop()
        finally:
            self.iq_recorder = None
        return path

    # ------------------------------------------------------------ 解码
    def set_decoder_enabled(self, kind, enabled):
        self.decoder_enabled[str(kind)] = bool(enabled)
        if enabled and kind not in self.decoders:
            self._make_decoder(kind)
        return True

    def _make_decoder(self, kind):
        """按类型建立解码器实例。"""
        mapping = {"APRS": APRSDecoder, "ACARS": ACARSDecoder, "POCSAG": POCSAGDecoder}
        cls = mapping.get(str(kind))
        if cls is None:
            return None
        try:
            self.decoders[kind] = cls()
        except Exception as exc:
            self.log.warning("创建解码器 %s 失败: %s", kind, exc)
            return None
        return self.decoders[kind]

    def _decode_audio(self, audio):
        """把音频送进已启用的音频域解码器。

        APRS / ACARS / POCSAG 均为 1200bps 音频域协议，采用 AFSK 相关解调后再喂给解码器。
        其余协议（ADS-B / DMR / P25 / D-STAR）需要专用基带前端，由插件提供。
        """
        active = [k for k, v in self.decoder_enabled.items() if v and k in ("APRS", "ACARS")]
        if not active:
            return
        bits = afsk1200_bits(np.asarray(audio, dtype=np.float64), self.demod.audio_rate)
        if bits is None or len(bits) < 200:
            return
        for kind in active:
            dec = self.decoders.get(kind) or self._make_decoder(kind)
            if dec is None:
                continue
            try:
                result = dec.feed_bits(bits) if hasattr(dec, "feed_bits") else None
                if result:
                    self._emit_decoder(kind, result)
            except Exception as exc:
                self.log.debug("解码 %s 失败: %s", kind, exc)

    def _emit_decoder(self, kind, result):
        try:
            self.decoder_queue.put_nowait({"kind": kind, "result": result,
                                           "freq": self._current_freq})
        except queue.Full:
            pass

    def reload_plugins(self):
        return True

    def log_transcript(self, text):
        try:
            path = os.path.join(paths.log_dir(), "transcript.log")
            with open(path, "a", encoding="utf-8") as fh:
                fh.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))
        except Exception:
            pass

    # ------------------------------------------------------------ 定时任务
    def on_schedule_event(self, event):
        """处理定时任务事件：开始/停止扫描与录音。"""
        try:
            etype = event.get("type") if isinstance(event, dict) else None
            if etype == "start":
                self.start_audio_recording()
            elif etype == "stop":
                self.stop_audio_recording()
            self._push_status("scheduler", str(event))
        except Exception as exc:
            self.log.warning("处理定时任务事件失败: %s", exc)


class AudioSink:
    """实时音频输出：sounddevice 可用时开一个输出流，否则静默降级。"""

    def __init__(self, rate=48000, device=None, blocksize=1024):
        try:
            import sounddevice as sd
        except Exception as exc:
            raise RuntimeError("未安装 sounddevice") from exc
        self._sd = sd
        self.rate = int(rate or 48000)
        self._queue = queue.Queue(maxsize=24)
        self._stream = sd.OutputStream(samplerate=self.rate, channels=1, dtype="float32",
                                       device=device, blocksize=int(blocksize),
                                       callback=self._callback)
        self._stream.start()

    def _callback(self, outdata, frames, time_info, status):
        need = frames
        filled = 0
        while filled < need:
            try:
                chunk = self._queue.get_nowait()
            except queue.Empty:
                break
            take = min(need - filled, len(chunk))
            outdata[filled:filled + take, 0] = chunk[:take]
            filled += take
        if filled < need:
            outdata[filled:, 0] = 0.0

    def write(self, audio):
        """把一段音频压入播放队列，队列满时丢弃最旧数据。"""
        chunk = np.asarray(audio, dtype=np.float32).ravel()
        if chunk.size == 0:
            return
        try:
            self._queue.put_nowait(chunk)
        except queue.Full:
            try:
                self._queue.get_nowait()
                self._queue.put_nowait(chunk)
            except queue.Empty:
                pass

    def close(self):
        try:
            self._stream.stop()
            self._stream.close()
        except Exception:
            pass


def afsk1200_bits(audio, sample_rate):
    """1200bps AFSK（Bell202）位流提取。

    用 1200Hz / 2200Hz 两路相关检测器逐位判决，输出 NRZI 解码后的比特列表。
    返回 None 表示数据不足或静音。
    """
    try:
        audio = np.asarray(audio, dtype=np.float64).ravel()
        if audio.size < sample_rate * 0.05:
            return None
        if float(np.sqrt(np.mean(audio ** 2))) < 1e-4:
            return None
        spp = int(round(float(sample_rate) / 1200.0))
        if spp < 2:
            return None
        count = audio.size // spp
        t = np.arange(spp) / float(sample_rate)
        ref_mark = np.cos(2 * np.pi * 1200.0 * t)
        ref_space = np.cos(2 * np.pi * 2200.0 * t)
        out = []
        last = 1
        for i in range(count):
            chunk = audio[i * spp:(i + 1) * spp]
            m = abs(float(np.dot(chunk, ref_mark)))
            s = abs(float(np.dot(chunk, ref_space)))
            bit = 1 if m > s else 0
            # NRZI：电平变化为 0，不变为 1（此处按 APRS 习惯做反转）
            out.append(1 if bit != last else 0)
            last = bit
        return out
    except Exception:
        return None
