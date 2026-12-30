# -*- coding: utf-8 -*-
"""IQ 原始样本录制：.cs16 数据 + .json 元信息，支持长时间录制与断电恢复。"""
import json
import os
import threading

import numpy as np

from 通用 import paths, timeutil


class IQRecorder:
    """把复基带样本按 16 位整数对写入文件，并维护元信息。"""

    def __init__(self, sample_rate=2.4e6, center_freq=100e6, directory=None,
                 name=None, meta_interval=2.0):
        self.sample_rate = float(sample_rate or 2.4e6)
        self.center_freq = float(center_freq or 0.0)
        self.directory = directory or paths.data_dir("iq")
        self.name = name or ("iq_%s" % timeutil.stamp())
        self._dat_path = os.path.join(self.directory, self.name + ".cs16")
        self._meta_path = os.path.join(self.directory, self.name + ".json")
        self._fh = None
        self._lock = threading.RLock()
        self._recording = False
        self.samples = 0
        self.start_time = ""
        self.meta_interval = float(meta_interval or 2.0)
        self._last_meta = 0.0
        self.last_error = None

    @property
    def recording(self):
        return self._recording

    @property
    def dat_path(self):
        return self._dat_path

    @property
    def meta_path(self):
        return self._meta_path

    def start(self):
        with self._lock:
            if self._recording:
                return self._dat_path
            try:
                paths.ensure_dir(self.directory)
                self._fh = open(self._dat_path, "wb")
            except OSError as exc:
                self.last_error = str(exc)
                raise RuntimeError("无法创建 IQ 文件: %s" % exc) from exc
            self._recording = True
            self.samples = 0
            self.start_time = timeutil.to_iso()
            self._write_meta()
            return self._dat_path

    def write(self, iq):
        """写入复数样本块，返回写入的样本数。"""
        x = np.asarray(iq, dtype=np.complex64).ravel()
        if x.size == 0:
            return 0
        with self._lock:
            if not self._recording or self._fh is None:
                return 0
            inter = np.empty(x.size * 2, dtype="<i2")
            inter[0::2] = np.clip(x.real, -1.0, 1.0) * 32767.0
            inter[1::2] = np.clip(x.imag, -1.0, 1.0) * 32767.0
            try:
                self._fh.write(inter.tobytes())
                self.samples += x.size
                now = timeutil.utc_now().timestamp()
                if now - self._last_meta >= self.meta_interval:
                    self._write_meta()
                    self._last_meta = now
                return x.size
            except OSError as exc:
                self.last_error = str(exc)
                return 0

    def _write_meta(self):
        meta = {
            "format": "cs16",
            "sample_rate": self.sample_rate,
            "center_freq": self.center_freq,
            "samples": int(self.samples),
            "duration": self.samples / self.sample_rate if self.sample_rate else 0.0,
            "start_time": self.start_time,
            "data_file": os.path.basename(self._dat_path),
        }
        try:
            with open(self._meta_path, "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=2)
        except OSError as exc:
            self.last_error = str(exc)

    def stop(self):
        with self._lock:
            if self._fh is not None:
                try:
                    self._fh.flush()
                    self._fh.close()
                except OSError as exc:
                    self.last_error = str(exc)
                finally:
                    self._fh = None
            self._recording = False
            self._write_meta()
            return self._dat_path

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.stop()
        return False
