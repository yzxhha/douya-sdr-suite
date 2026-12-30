# -*- coding: utf-8 -*-
"""音频录制：解调后的 WAV 录音，线程安全写入，支持定时任务联动。"""
import os
import threading
import wave

import numpy as np

from 通用 import paths, timeutil


class RecorderError(RuntimeError):
    """录音状态错误。"""


class AudioRecorder:
    """16 位单声道 WAV 录音器。"""

    def __init__(self, sample_rate=48000, directory=None, name=None):
        self.sample_rate = int(sample_rate or 48000)
        self.directory = directory or paths.data_dir("recordings")
        self.name = name or ("rec_%s.wav" % timeutil.stamp())
        self._path = os.path.join(self.directory, self.name)
        self._wave = None
        self._lock = threading.RLock()
        self._recording = False
        self.frames_written = 0
        self.last_error = None

    @property
    def recording(self):
        return self._recording

    @property
    def path(self):
        return self._path

    def start(self):
        with self._lock:
            if self._recording:
                return self._path
            try:
                paths.ensure_dir(self.directory)
                self._wave = wave.open(self._path, "wb")
                self._wave.setnchannels(1)
                self._wave.setsampwidth(2)
                self._wave.setframerate(self.sample_rate)
                self._recording = True
                self.frames_written = 0
                return self._path
            except (OSError, wave.Error) as exc:
                self._wave = None
                self._recording = False
                self.last_error = str(exc)
                raise RecorderError("无法开始录音: %s" % exc) from exc

    def write(self, audio):
        """写入浮点音频（-1~1），自动裁剪为 16 位。"""
        x = np.asarray(audio, dtype=np.float64).ravel()
        if x.size == 0:
            return 0
        with self._lock:
            if not self._recording or self._wave is None:
                return 0
            pcm = np.clip(x, -1.0, 1.0)
            pcm = (pcm * 32767.0).astype("<i2")
            try:
                self._wave.writeframes(pcm.tobytes())
                self.frames_written += pcm.size
                return pcm.size
            except (OSError, wave.Error) as exc:
                self.last_error = str(exc)
                return 0

    def stop(self):
        with self._lock:
            if self._wave is not None:
                try:
                    self._wave.close()
                except (OSError, wave.Error) as exc:
                    self.last_error = str(exc)
                finally:
                    self._wave = None
            self._recording = False
            return self._path

    def duration(self):
        return float(self.frames_written) / float(self.sample_rate) if self.sample_rate else 0.0

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.stop()
        return False


def read_wav(path):
    """读取 WAV，返回 (浮点数组, 采样率)；文件不存在或格式错误返回 (None, 0)。"""
    if not path or not os.path.exists(path):
        return None, 0
    try:
        w = wave.open(path, "rb")
    except (OSError, wave.Error) as exc:
        raise RecorderError("读取 WAV 失败: %s" % exc) from exc
    try:
        channels = w.getnchannels()
        rate = w.getframerate()
        width = w.getsampwidth()
        frames = w.readframes(w.getnframes())
    except (OSError, wave.Error) as exc:
        raise RecorderError("读取 WAV 失败: %s" % exc) from exc
    finally:
        try:
            w.close()
        except Exception:
            pass
    if width != 2:
        raise RecorderError("仅支持 16 位 WAV")
    data = np.frombuffer(frames, dtype="<i2").astype(np.float64) / 32768.0
    if channels > 1:
        data = data[::channels]
    return data, rate
