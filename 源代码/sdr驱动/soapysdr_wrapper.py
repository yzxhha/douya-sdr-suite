# -*- coding: utf-8 -*-
"""SoapySDR 通用驱动封装：覆盖 Airspy、HackRF、SDRplay、Lime、Pluto、BladeRF 等。"""
import numpy as np

from sdr驱动.source_base import BaseSource, SdrError
from 通用 import logger

_log = logger.get("sdr.soapy")

# 设备类型 -> SoapySDR 驱动关键字
SOAPY_DRIVER_MAP = {
    "airspy": "airspy",
    "hackrf": "hackrf",
    "sdrplay": "sdrplay",
    "lime": "lime",
    "plutosdr": "plutosdr",
    "bladerf": "bladerf",
    "funcube": "fcdproplus",
    "rtlsdr": "rtlsdr",
    "soapy": "rtlsdr",
}


class SoapySource(BaseSource):
    """基于 SoapySDR 的通用数据源。"""

    driver = "soapy"

    def __init__(self, sample_rate=2.4e6, center_freq=100e6, device_args=None,
                 driver_key="rtlsdr", gain=0.0, antenna="RX", channel=0):
        super().__init__(sample_rate, center_freq)
        self.driver_key = driver_key or "rtlsdr"
        self.channel = int(channel or 0)
        self.device_args = dict(device_args or {})
        self.device_args.setdefault("driver", self.driver_key)
        self.gain = float(gain or 0.0)
        self.antenna = antenna or "RX"
        self._dev = None
        self._stream = None
        self.name = "SoapySDR 设备"
        self.serial = ""

    def open(self):
        try:
            import SoapySDR
            from SoapySDR import SOAPY_SDR_RX, SOAPY_SDR_CF32
        except ImportError as exc:
            raise SdrError("driver_missing", "未安装 SoapySDR Python 绑定") from exc
        try:
            self._dev = SoapySDR.Device(self.device_args)
            self._dev.setSampleRate(SoapySDR.SOAPY_SDR_RX, self.channel, self._sample_rate)
            self._dev.setFrequency(SoapySDR.SOAPY_SDR_RX, self.channel, self._center_freq)
            try:
                self._dev.setGain(SoapySDR.SOAPY_SDR_RX, self.channel, self.gain)
            except Exception:
                pass
            try:
                self._dev.setAntenna(SoapySDR.SOAPY_SDR_RX, self.channel, self.antenna)
            except Exception:
                pass
            self._stream = self._dev.setupStream(SoapySDR.SOAPY_SDR_RX, SOAPY_SDR_CF32, [self.channel])
            self._dev.activateStream(self._stream)
            self._opened = True
            self._mod = SoapySDR
            self._cf32 = SOAPY_SDR_CF32
            self._rx = SOAPY_SDR_RX
            return True
        except SdrError:
            raise
        except Exception as exc:
            self._dev = None
            raise SdrError("open_failed", "SoapySDR 打开失败: %s" % exc) from exc

    def close(self):
        try:
            if self._dev is not None:
                try:
                    self._dev.deactivateStream(self._stream)
                except Exception:
                    pass
                try:
                    self._dev.closeStream(self._stream)
                except Exception:
                    pass
                try:
                    self._dev.close()
                except Exception:
                    pass
        except Exception as exc:
            _log.warning("关闭 SoapySDR 异常: %s", exc)
        finally:
            self._dev = None
            self._stream = None
            self._opened = False

    def read_samples(self, count):
        if self._dev is None or not self._opened:
            raise SdrError("closed", "SoapySDR 尚未打开")
        count = int(count)
        buf = np.zeros(count, dtype=np.complex64)
        try:
            ret = self._dev.readStream(self._stream, [buf], count, timeoutUs=500000)
            if ret.ret < 0:
                raise SdrError("io", "SoapySDR 读取错误码 %d" % ret.ret)
            if ret.ret == 0:
                raise SdrError("io", "SoapySDR 读取超时")
            return buf[:ret.ret]
        except SdrError:
            raise
        except Exception as exc:
            self.close()
            raise SdrError("io", "SoapySDR 读取失败: %s" % exc) from exc

    def set_sample_rate(self, rate):
        rate = super().set_sample_rate(rate)
        if self._dev is not None:
            try:
                self._dev.setSampleRate(self._rx, self.channel, rate)
            except Exception as exc:
                raise SdrError("param", "设置采样率失败: %s" % exc) from exc
        return rate

    def set_center_freq(self, freq):
        freq = super().set_center_freq(freq)
        if self._dev is not None:
            try:
                self._dev.setFrequency(self._rx, self.channel, freq)
            except Exception as exc:
                raise SdrError("param", "设置频率失败: %s" % exc) from exc
        return freq

    def set_gain(self, gain):
        self.gain = float(gain or 0.0)
        if self._dev is not None:
            try:
                self._dev.setGain(self._rx, self.channel, self.gain)
            except Exception as exc:
                raise SdrError("param", "设置增益失败: %s" % exc) from exc
        return self.gain

    def gain_range(self):
        if self._dev is None:
            return (0.0, 50.0, 1.0)
        try:
            info = self._dev.getGainRange(self._rx, self.channel)
            return (float(info.minimum()), float(info.maximum()), float(info.step()))
        except Exception:
            return (0.0, 50.0, 1.0)

    def antenna_list(self):
        if self._dev is None:
            return []
        try:
            return list(self._dev.listAntennas(self._rx, self.channel))
        except Exception:
            return []

    @property
    def frequency_range(self):
        if self._dev is None:
            return (0.0, 0.0)
        try:
            info = self._dev.getFrequencyRange(self._rx, self.channel)[0]
            return (float(info.minimum()), float(info.maximum()))
        except Exception:
            return (0.0, 0.0)
