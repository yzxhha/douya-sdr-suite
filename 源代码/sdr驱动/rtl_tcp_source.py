# -*- coding: utf-8 -*-
"""RTL-TCP 网络数据源：把任意一台跑着 rtl_tcp / rtl_tcp 兼容服务的主机当成 SDR 使用。

支持的场景：
- 树莓派 + RTL-SDR 挂在远端，局域网/公网通过 rtl_tcp 共享；
- Android 手机上的 rtl_tcp 服务端；
- 任何实现了 rtl_tcp 协议（magic "RTL0"）的转发服务、集群网关。

协议要点（rtl_tcp 官方实现的极小子集）：
- 连接后服务端先发 12 字节头：4 字节 magic + tuner type(uint32) + 可调增益档位数(uint32)，大端；
- 之后全是 8bit 无符号 IQ 交织数据流；
- 控制命令为 1 字节命令 + 4 字节参数（大端）：
  0x01 中心频率(Hz)、0x02 采样率(SPS)、0x03 增益模式、0x04 增益(0.1dB)、0x0e 偏置供电。
"""

import socket
import struct

import numpy as np

from sdr驱动.source_base import BaseSource, SdrError

HDR = struct.Struct(">4sII")
CMD = struct.Struct(">BI")

CMD_SET_FREQ = 0x01
CMD_SET_RATE = 0x02
CMD_SET_GAIN_MODE = 0x03
CMD_SET_GAIN = 0x04
CMD_SET_PPM = 0x05
CMD_SET_BIAS_TEE = 0x0E


class RtlTcpSource(BaseSource):
    """rtl_tcp 客户端数据源。"""

    driver = "rtl_tcp"

    def __init__(self, host="127.0.0.1", port=1234, sample_rate=2.4e6,
                 center_freq=100e6, gain=0.0, ppm=0, freq_range=(24e6, 1766e6)):
        super().__init__(sample_rate, center_freq)
        self.host = str(host or "127.0.0.1")
        self.port = int(port or 1234)
        self.gain = float(gain or 0.0)
        self.ppm = int(ppm or 0)
        self.gain_count = 0
        self.tuner_type = 0
        self.name = "RTL-TCP 网络设备 %s:%d" % (self.host, self.port)
        self.serial = "%s:%d" % (self.host, self.port)
        self._freq_range = tuple(freq_range) if freq_range else (24e6, 1766e6)
        self._sock = None
        self._buf = b""

    # ------------------------------------------------------------ 连接
    def open(self):
        try:
            sock = socket.create_connection((self.host, self.port), timeout=6.0)
        except OSError as exc:
            raise SdrError("open_failed", "无法连接 %s:%d（%s）" % (self.host, self.port, exc)) from exc
        sock.settimeout(4.0)
        try:
            header = b""
            while len(header) < HDR.size:
                chunk = sock.recv(HDR.size - len(header))
                if not chunk:
                    raise SdrError("io", "网络设备在握手阶段断开")
                header += chunk
            magic, tuner_type, gain_count = HDR.unpack(header)
            if magic != b"RTL0":
                raise SdrError("open_failed", "对端不是 rtl_tcp 服务（magic=%r）" % magic)
            self.tuner_type = int(tuner_type)
            self.gain_count = int(gain_count)
            self._sock = sock
            self._buf = b""
            self._send(CMD_SET_RATE, int(self._sample_rate))
            self._send(CMD_SET_FREQ, int(self._center_freq))
            if self.ppm:
                self._send(CMD_SET_PPM, int(self.ppm))
            # 0=自动增益，1=手动；给出具体增益值时切手动
            if self.gain > 0:
                self._send(CMD_SET_GAIN_MODE, 1)
                self._send(CMD_SET_GAIN, int(round(self.gain * 10)))
            else:
                self._send(CMD_SET_GAIN_MODE, 0)
        except SdrError:
            sock.close()
            raise
        except OSError as exc:
            sock.close()
            raise SdrError("io", "rtl_tcp 握手失败：%s" % exc) from exc
        self._opened = True
        return True

    def close(self):
        self._opened = False
        sock, self._sock = self._sock, None
        self._buf = b""
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass

    # ------------------------------------------------------------ 命令
    def _send(self, cmd, param):
        if self._sock is None:
            return False
        try:
            self._sock.sendall(CMD.pack(cmd, int(param) & 0xFFFFFFFF))
            return True
        except OSError as exc:
            raise SdrError("io", "向网络设备发送命令失败：%s" % exc) from exc

    def set_center_freq(self, freq):
        freq = super().set_center_freq(freq)
        self._send(CMD_SET_FREQ, int(freq))
        return freq

    def set_sample_rate(self, rate):
        rate = super().set_sample_rate(rate)
        self._send(CMD_SET_RATE, int(rate))
        return rate

    def set_gain(self, gain):
        try:
            gain = float(gain)
        except (TypeError, ValueError):
            raise SdrError("param", "增益必须是数字")
        self.gain = gain
        self._send(CMD_SET_GAIN_MODE, 1)
        self._send(CMD_SET_GAIN, int(round(gain * 10)))
        return gain

    def set_bias_tee(self, on):
        """RTL-SDR Blog 等支持偏置供电的棒子：给有源天线/LNA 供电。"""
        self._send(CMD_SET_BIAS_TEE, 1 if on else 0)
        return bool(on)

    def gain_range(self):
        # rtl_tcp 的增益单位是 0.1dB，档位数由服务端在握手中告知
        return (0.0, 49.6, 0.1)

    @property
    def frequency_range(self):
        return self._freq_range

    # ------------------------------------------------------------ 数据
    def read_samples(self, count):
        try:
            count = int(count)
        except (TypeError, ValueError):
            raise SdrError("param", "采样点数必须是整数")
        if count <= 0:
            raise SdrError("param", "采样点数必须大于 0")
        if not self._opened or self._sock is None:
            raise SdrError("closed", "网络设备尚未连接")
        need = count * 2  # 每个复数样本 = 1 字节 I + 1 字节 Q
        while len(self._buf) < need:
            try:
                chunk = self._sock.recv(max(need - len(self._buf), 8192))
            except socket.timeout:
                raise SdrError("io", "网络设备数据超时")
            except OSError as exc:
                raise SdrError("io", "网络设备读取失败：%s" % exc) from exc
            if not chunk:
                raise SdrError("io", "网络设备已断开")
            self._buf += chunk
        raw, self._buf = self._buf[:need], self._buf[need:]
        data = np.frombuffer(raw, dtype=np.uint8).astype(np.float32)
        i = (data[0::2] - 127.5) / 128.0
        q = (data[1::2] - 127.5) / 128.0
        return (i + 1j * q).astype(np.complex64)
