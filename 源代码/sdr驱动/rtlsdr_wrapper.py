# -*- coding: utf-8 -*-
"""RTL-SDR（RTL2832U 系列）驱动封装。所有硬件调用都包裹异常，绝不直接崩溃。"""
import numpy as np

from sdr驱动.source_base import BaseSource, SdrError
from 通用 import logger

_log = logger.get("sdr.rtlsdr")


class RtlSdrSource(BaseSource):
    """基于 pyrtlsdr 的数据源。"""

    driver = "rtlsdr"

    def __init__(self, sample_rate=2.4e6, center_freq=100e6, gain="auto",
                 ppm=0, index=0, freq_range=(24e6, 1766e6)):
        super().__init__(sample_rate, center_freq)
        self.index = int(index or 0)
        self.gain_mode = gain
        self.ppm = int(ppm or 0)
        self._freq_range = freq_range
        self._dev = None
        self.name = "RTL-SDR"
        self.serial = ""

    def open(self):
        try:
            from rtlsdr import RtlSdr
        except ImportError as exc:
            raise SdrError("driver_missing", "未安装 pyrtlsdr，请执行 pip install pyrtlsdr") from exc
        try:
            self._dev = RtlSdr(device_index=self.index)
            self._dev.sample_rate = self._sample_rate
            self._dev.center_freq = self._center_freq
            if self.ppm:
                self._dev.freq_correction = self.ppm
            if self.gain_mode in ("auto", "Auto") or self.gain_mode is None:
                self._dev.gain = "auto"
            else:
                try:
                    self._dev.gain = float(self.gain_mode)
                except (TypeError, ValueError, OSError):
                    self._dev.gain = "auto"
            try:
                self.serial = str(self._dev.get_serial_number() or "")
            except Exception:
                self.serial = ""
            self._opened = True
            _log.info("RTL-SDR 已打开: %s %s", self.serial, self._sample_rate)
            return True
        except SdrError:
            raise
        except Exception as exc:
            self._dev = None
            raise SdrError("open_failed", "打开 RTL-SDR 失败: %s" % exc) from exc

    def close(self):
        try:
            if self._dev is not None:
                self._dev.close()
        except Exception as exc:
            _log.warning("关闭 RTL-SDR 异常: %s", exc)
        finally:
            self._dev = None
            self._opened = False

    def read_samples(self, count):
        if self._dev is None or not self._opened:
            raise SdrError("closed", "RTL-SDR 尚未打开")
        try:
            data = self._dev.read_samples(int(count))
            arr = np.asarray(data, dtype=np.complex64)
            if arr.size == 0:
                raise SdrError("io", "RTL-SDR 返回空数据")
            return arr
        except SdrError:
            raise
        except Exception as exc:
            # 设备被拔出等致命错误：先释放句柄再抛错，交给管理器重连
            self.close()
            raise SdrError("io", "RTL-SDR 读取失败: %s" % exc) from exc

    def set_sample_rate(self, rate):
        rate = super().set_sample_rate(rate)
        if self._dev is not None:
            try:
                self._dev.sample_rate = rate
            except Exception as exc:
                raise SdrError("param", "设置采样率失败: %s" % exc) from exc
        return rate

    def set_center_freq(self, freq):
        freq = super().set_center_freq(freq)
        if self._dev is not None:
            try:
                self._dev.center_freq = freq
            except Exception as exc:
                raise SdrError("param", "设置中心频率失败: %s" % exc) from exc
        return freq

    def set_gain(self, gain):
        if self._dev is None:
            return 0.0
        try:
            if gain in ("auto", None):
                self._dev.gain = "auto"
                return 0.0
            self._dev.gain = float(gain)
            return float(gain)
        except Exception as exc:
            raise SdrError("param", "设置增益失败: %s" % exc) from exc

    def set_ppm(self, ppm):
        self.ppm = int(ppm or 0)
        if self._dev is not None:
            try:
                self._dev.freq_correction = self.ppm
            except Exception as exc:
                raise SdrError("param", "设置 PPM 校正失败: %s" % exc) from exc
        return self.ppm

    def gain_range(self):
        if self._dev is None:
            return (0.0, 49.6, 0.1)
        try:
            gains = [float(g) for g in self._dev.get_gains() if g == g]
            if gains:
                return (min(gains), max(gains), 0.1)
        except Exception:
            pass
        return (0.0, 49.6, 0.1)

    @property
    def frequency_range(self):
        return self._freq_range
