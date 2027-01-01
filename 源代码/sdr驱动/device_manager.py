# -*- coding: utf-8 -*-
"""设备管理器：创建数据源、热插拔监测、断线重连、按设备保存独立配置。"""
import queue
import threading
import time

from sdr驱动 import device_scanner
from sdr驱动.mock_source import MockSource, default_mock
from sdr驱动.rtl_tcp_source import RtlTcpSource
from sdr驱动.rtlsdr_wrapper import RtlSdrSource
from sdr驱动.soapysdr_wrapper import SoapySource, SOAPY_DRIVER_MAP
from sdr驱动.source_base import BaseSource, SdrError
from 通用 import logger

_log = logger.get("sdr.manager")


class DeviceManager:
    """设备生命周期唯一入口，线程安全。"""

    def __init__(self, config=None, on_event=None):
        self._config = config
        self._on_event = on_event
        self._lock = threading.RLock()
        self.current = None
        self.current_info = None
        self._monitor = None
        self._running = False
        self._known_keys = set()

    # ---------- 事件 ----------
    def _emit(self, kind, payload=None):
        _log.info("设备事件: %s %s", kind, payload)
        if callable(self._on_event):
            try:
                self._on_event(kind, payload)
            except Exception as exc:
                _log.warning("设备事件回调异常: %s", exc)

    # ---------- 创建 ----------
    def create_source(self, info):
        """按设备类型创建数据源；任何驱动缺失都回落到模拟源并发出告警。"""
        if info is None:
            return None
        if info.driver == "mock" or getattr(info, "mock", False):
            src = default_mock()
            src.name = info.name
            src.serial = info.serial
            return src
        cfg = self._config.device_section(info.key) if self._config else {}
        rate = cfg.get("sample_rate", 2400000)
        ppm = cfg.get("ppm", 0)
        gain = cfg.get("gain", "auto")
        try:
            if info.driver == "rtlsdr":
                return RtlSdrSource(sample_rate=rate, center_freq=100e6, gain=gain,
                                    ppm=ppm, freq_range=info.freq)
            if info.driver == "rtl_tcp":
                # 网络设备：host/port 来自设备信息，断开只影响这条连接
                return RtlTcpSource(host=info.host, port=info.port, sample_rate=rate,
                                    center_freq=100e6, ppm=ppm, freq_range=info.freq)
            if info.driver in SOAPY_DRIVER_MAP:
                return SoapySource(sample_rate=rate, center_freq=100e6,
                                   driver_key=SOAPY_DRIVER_MAP[info.driver], gain=0.0)
            if info.driver == "auto":
                # 通用设备：让 SoapySDR 按 VID/PID 自动选驱动（rtlsdr/hackrf/airspy…）
                args = {}
                if info.vid and info.pid:
                    args = {"driver": "rtlsdr"}
                return SoapySource(sample_rate=rate, center_freq=100e6,
                                   driver_key="rtlsdr", device_args=args)
        except SdrError as exc:
            _log.warning("创建 %s 数据源失败: %s，改用模拟源", info.driver, exc)
        _log.warning("驱动 %s 未就绪，改用模拟源", info.driver)
        src = default_mock()
        src.name = info.name + "（模拟）"
        src.serial = info.serial or info.key
        return src

    def open(self, info):
        """打开设备并应用该设备的独立配置。失败抛 SdrError。"""
        src = self.create_source(info)
        if src is None:
            raise SdrError("open_failed", "无法为设备创建数据源")
        try:
            src.open()
        except SdrError:
            raise
        except Exception as exc:
            raise SdrError("open_failed", str(exc)) from exc
        with self._lock:
            if self.current is not None:
                try:
                    self.current.close()
                except Exception:
                    pass
            self.current = src
            self.current_info = info
        self._apply_config(src, info)
        self._emit("connected", info)
        return src

    def _apply_config(self, src, info):
        if not self._config or not info:
            return
        cfg = self._config.device_section(info.key)
        try:
            src.set_sample_rate(cfg.get("sample_rate", 2400000))
        except SdrError as exc:
            _log.warning("应用采样率失败: %s", exc)
        try:
            src.set_center_freq(cfg.get("last_frequency", 100e6))
        except SdrError as exc:
            _log.warning("应用频率失败: %s", exc)

    def close(self):
        with self._lock:
            if self.current is not None:
                try:
                    self.current.close()
                except Exception as exc:
                    _log.warning("关闭设备异常: %s", exc)
            self.current = None
            self.current_info = None

    def save_current(self):
        """把当前频率等参数写回该设备配置。"""
        if not (self._config and self.current and self.current_info):
            return False
        key = self.current_info.key
        self._config.set_device_value(key, "last_frequency", self.current.center_freq)
        self._config.set_device_value(key, "sample_rate", self.current.sample_rate)
        return True

    # ---------- 热插拔 ----------
    def start_monitor(self, interval=2.0):
        if self._running:
            return
        self._running = True
        self._known_keys = {d.key for d in device_scanner.scan_devices(include_mock=False, include_network=False)}
        self._monitor = threading.Thread(target=self._poll_loop, args=(interval,),
                                         name="hotplug", daemon=True)
        self._monitor.start()

    def stop_monitor(self):
        self._running = False
        if self._monitor is not None:
            self._monitor.join(timeout=2.0)
            self._monitor = None

    def _poll_loop(self, interval):
        while self._running:
            try:
                self.check_once()
            except Exception as exc:
                _log.warning("热插拔检测异常: %s", exc)
            time.sleep(max(0.5, float(interval)))

    def check_once(self):
        """执行一次热插拔检查，返回事件列表（便于测试）。"""
        events = []
        found = device_scanner.scan_devices(include_mock=False, include_network=False)
        keys = {d.key for d in found}
        added = keys - self._known_keys
        removed = self._known_keys - keys
        self._known_keys = keys
        if removed:
            events.append(("removed", removed))
            if self.current_info and self.current_info.key in removed:
                self.close()
                self._emit("disconnected", self.current_info)
        if added:
            events.append(("added", added))
            self._emit("reconnected", [d for d in found if d.key in added])
        return events


def gain_steps(lo, hi, step):
    """把增益范围展开成可用档位，参数非法时返回空列表。"""
    try:
        lo, hi, step = float(lo), float(hi), float(step)
    except (TypeError, ValueError):
        return []
    if step <= 0 or hi < lo:
        return []
    n = int(round((hi - lo) / step)) + 1
    return [round(lo + i * step, 2) for i in range(min(n, 200))]


class StreamWorker:
    """后台取数线程：把 IQ 块放进队列，丢旧保新，绝不阻塞 UI。"""

    def __init__(self, source, block_size=4096, queue_depth=6, on_error=None):
        if source is None:
            raise SdrError("param", "数据源不能为空")
        self.source = source
        self.block_size = int(block_size or 4096)
        self.queue = queue.Queue(maxsize=max(1, int(queue_depth)))
        self.on_error = on_error
        self._stop = threading.Event()
        self._thread = None
        self.error = None
        self.samples_read = 0

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="iq-stream", daemon=True)
        self._thread.start()

    def _run(self):
        while not self._stop.is_set():
            try:
                block = self.source.read_samples(self.block_size)
            except SdrError as exc:
                self.error = str(exc)
                if callable(self.on_error):
                    try:
                        self.on_error(exc)
                    except Exception:
                        pass
                break
            except Exception as exc:  # 兜底，防止线程静默死亡
                self.error = str(exc)
                if callable(self.on_error):
                    try:
                        self.on_error(exc)
                    except Exception:
                        pass
                break
            if block is None or len(block) == 0:
                continue
            self.samples_read += len(block)
            try:
                self.queue.put_nowait(block)
            except queue.Full:
                try:
                    self.queue.get_nowait()
                    self.queue.put_nowait(block)
                except queue.Empty:
                    pass

    def get_block(self, timeout=0.2):
        """取一个数据块，超时返回 None。"""
        try:
            return self.queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    @property
    def is_running(self):
        return bool(self._thread and self._thread.is_alive())
