# -*- coding: utf-8 -*-
"""SDR 设备识别与扫描：USB VID/PID 匹配已知设备数据库，支持热插拔轮询。"""
import os
import time

from 通用 import logger, paths

_log = logger.get("sdr.scanner")

# 支持的设备数据库：VID/PID 按公开资料整理，Tuner 仅用于展示
DEVICE_DB = [
    {"name": "RTL-SDR Blog V3", "driver": "rtlsdr", "vid": 0x0BDA, "pid": 0x2838,
     "tuner": "R820T2", "freq": (24e6, 1766e6), "rates": (225001, 3200000)},
    {"name": "RTL-SDR Blog V4", "driver": "rtlsdr", "vid": 0x0BDA, "pid": 0x2838,
     "tuner": "R828D", "freq": (24e6, 1766e6), "rates": (225001, 3200000)},
    {"name": "RTL2832U 通用棒", "driver": "rtlsdr", "vid": 0x0BDA, "pid": 0x2832,
     "tuner": "R820T", "freq": (24e6, 1766e6), "rates": (225001, 3200000)},
    {"name": "R820T 电视棒", "driver": "rtlsdr", "vid": 0x0BDA, "pid": 0x2838,
     "tuner": "R820T", "freq": (24e6, 1766e6), "rates": (225001, 3200000)},
    {"name": "R820T2 电视棒", "driver": "rtlsdr", "vid": 0x0BDA, "pid": 0x2838,
     "tuner": "R820T2", "freq": (24e6, 1766e6), "rates": (225001, 3200000)},
    {"name": "R828D 电视棒", "driver": "rtlsdr", "vid": 0x0BDA, "pid": 0x2838,
     "tuner": "R828D", "freq": (24e6, 1766e6), "rates": (225001, 3200000)},
    {"name": "Airspy Mini", "driver": "airspy", "vid": 0x1D50, "pid": 0x60A1,
     "tuner": "R820T", "freq": (24e6, 1700e6), "rates": (3000000, 6000000)},
    {"name": "Airspy R2", "driver": "airspy", "vid": 0x1D50, "pid": 0x60A1,
     "tuner": "R820T2", "freq": (24e6, 1700e6), "rates": (3000000, 10000000)},
    {"name": "Airspy HF+", "driver": "airspy", "vid": 0x1D50, "pid": 0x60C0,
     "tuner": "HF+", "freq": (500e3, 31e6), "rates": (768000, 456000)},
    {"name": "HackRF One", "driver": "hackrf", "vid": 0x1D50, "pid": 0x6089,
     "tuner": "MAX2837", "freq": (1e6, 6000e6), "rates": (2000000, 20000000)},
    {"name": "HackRF Jack", "driver": "hackrf", "vid": 0x1D50, "pid": 0x6089,
     "tuner": "MAX2839", "freq": (1e6, 6000e6), "rates": (2000000, 20000000)},
    {"name": "SDRplay RSP1", "driver": "sdrplay", "vid": 0x1DF7, "pid": 0x2500,
     "tuner": "RSP1", "freq": (500e3, 2000e6), "rates": (2000000, 10000000)},
    {"name": "SDRplay RSP1A", "driver": "sdrplay", "vid": 0x1DF7, "pid": 0x3000,
     "tuner": "RSP1A", "freq": (1e6, 2000e6), "rates": (2000000, 10000000)},
    {"name": "SDRplay RSP2", "driver": "sdrplay", "vid": 0x1DF7, "pid": 0x3001,
     "tuner": "RSP2", "freq": (1e6, 2000e6), "rates": (2000000, 10000000)},
    {"name": "SDRplay RSPdx", "driver": "sdrplay", "vid": 0x1DF7, "pid": 0x3020,
     "tuner": "RSPdx", "freq": (1e6, 2000e6), "rates": (2000000, 10000000)},
    {"name": "LimeSDR Mini", "driver": "lime", "vid": 0x0403, "pid": 0x6108,
     "tuner": "LMS7002M", "freq": (10e6, 3500e6), "rates": (1000000, 30000000)},
    {"name": "LimeSDR USB", "driver": "lime", "vid": 0x0403, "pid": 0x6107,
     "tuner": "LMS7002M", "freq": (10e6, 3500e6), "rates": (1000000, 30000000)},
    {"name": "PlutoSDR", "driver": "plutosdr", "vid": 0x0456, "pid": 0xB673,
     "tuner": "AD9363", "freq": (70e6, 6000e6), "rates": (1000000, 61000000)},
    {"name": "BladeRF", "driver": "bladerf", "vid": 0x2CF0, "pid": 0x5250,
     "tuner": "LMS6002D", "freq": (300e6, 3800e6), "rates": (1000000, 40000000)},
    {"name": "Funcube Dongle Pro+", "driver": "funcube", "vid": 0x04D8, "pid": 0xFB31,
     "tuner": "FCD", "freq": (150e3, 1900e6), "rates": (48000, 192000)},
]

DRIVERS = ("rtlsdr", "airspy", "hackrf", "sdrplay", "lime", "plutosdr", "bladerf",
           "funcube", "soapy", "mock")

SUPPORTED_DEVICE_COUNT = 20


class DeviceInfo:
    """一台已识别设备的信息。"""

    __slots__ = ("name", "driver", "serial", "vid", "pid", "tuner", "freq",
                 "rates", "product", "mock")

    def __init__(self, name="", driver="", serial="", vid=0, pid=0, tuner="",
                 freq=(0, 0), rates=(0, 0), product="", mock=False):
        self.name = name or "未识别设备"
        self.driver = driver or ""
        self.serial = serial or ""
        self.vid = int(vid or 0)
        self.pid = int(pid or 0)
        self.tuner = tuner
        self.freq = tuple(freq) if freq else (0, 0)
        self.rates = tuple(rates) if rates else (0, 0)
        self.product = product or ""
        self.mock = bool(mock)

    @property
    def key(self):
        """设备唯一标识：优先序列号，其次 VID:PID。"""
        if self.serial:
            return "%s-%s" % (self.driver, self.serial)
        return "%s-%04x%04x" % (self.driver or "unknown", self.vid, self.pid)

    def label(self):
        if self.serial:
            return "%s (%s)" % (self.name, self.serial)
        return self.name

    def to_dict(self):
        return {
            "name": self.name, "driver": self.driver, "serial": self.serial,
            "vid": "%04x" % self.vid, "pid": "%04x" % self.pid, "tuner": self.tuner,
            "min_freq": self.freq[0], "max_freq": self.freq[1], "mock": self.mock,
        }

    def __repr__(self):
        return "<DeviceInfo %s %04x:%04x>" % (self.name, self.vid, self.pid)


def identify(vid, pid, product=""):
    """按 VID/PID（以及可选产品描述）匹配设备库；未匹配返回 None。"""
    try:
        vid = int(vid)
        pid = int(pid)
    except (TypeError, ValueError):
        return None
    cands = [d for d in DEVICE_DB if d["vid"] == vid and d["pid"] == pid]
    if not cands:
        return None
    chosen = cands[0]
    if product:
        up = product.upper()
        for c in cands:
            token = c["name"].upper().split()[0]
            tuner = c["tuner"].upper()
            if tuner and tuner in up:
                chosen = c
                break
            if token and token in up:
                chosen = c
                break
    return DeviceInfo(chosen["name"], chosen["driver"], "", vid, pid,
                      chosen["tuner"], chosen["freq"], chosen["rates"], product)


def _enum_usb_sysfs():
    """Linux：从 sysfs 读取已插入 USB 设备。"""
    base = "/sys/bus/usb/devices"
    out = []
    if not os.path.isdir(base):
        return out
    for name in sorted(os.listdir(base)):
        devdir = os.path.join(base, name)
        try:
            with open(os.path.join(devdir, "idVendor"), "r", encoding="utf-8") as f:
                vid = int(f.read().strip(), 16)
            with open(os.path.join(devdir, "idProduct"), "r", encoding="utf-8") as f:
                pid = int(f.read().strip(), 16)
        except (OSError, ValueError):
            continue
        serial, product = "", ""
        for fname, var in (("serial", "serial"), ("product", "product")):
            try:
                with open(os.path.join(devdir, fname), "r", encoding="utf-8") as f:
                    val = f.read().strip()
                if var == "serial":
                    serial = val
                else:
                    product = val
            except OSError:
                continue
        out.append({"vid": vid, "pid": pid, "serial": serial, "product": product})
    return out


def _enum_usb_pyusb():
    out = []
    try:
        import usb.core
        for dev in usb.core.find(find_all=True):
            out.append({"vid": int(dev.idVendor), "pid": int(dev.idProduct),
                        "serial": getattr(dev, "serial_number", "") or "",
                        "product": getattr(dev, "product", "") or ""})
    except Exception as exc:  # pyusb 未安装或无权限都要安静跳过
        _log.debug("pyusb 枚举不可用: %s", exc)
    return out


def enumerate_usb():
    """返回当前系统中所有 USB 设备条目（失败时返回空列表，绝不抛异常）。"""
    try:
        entries = _enum_usb_sysfs()
        if entries:
            return entries
        return _enum_usb_pyusb()
    except Exception as exc:
        _log.warning("USB 枚举失败: %s", exc)
        return []


def scan_devices(usb_entries=None, include_mock=True):
    """扫描并识别设备，返回 DeviceInfo 列表。"""
    entries = usb_entries if usb_entries is not None else enumerate_usb()
    found = []
    seen = set()
    for e in entries or []:
        if not isinstance(e, dict):
            continue
        info = identify(e.get("vid"), e.get("pid"), e.get("product", ""))
        if info is None:
            _log.debug("未识别 USB 设备 %04x:%04x", int(e.get("vid", 0) or 0),
                       int(e.get("pid", 0) or 0))
            continue
        info.serial = e.get("serial", "") or ""
        if info.key in seen:
            continue
        seen.add(info.key)
        found.append(info)
    if not found and include_mock:
        found.append(mock_device())
    return found


def mock_device():
    """内置模拟设备：没有真实硬件时保证软件可完整演示与自测。"""
    return DeviceInfo("模拟SDR设备（用于演示与自测）", "mock", "MOCK-0001", 0x1234, 0x5678,
                      "虚拟", (0.0, 1766e6), (48000, 20000000), "Douya Mock", True)


def probe_sound_devices():
    """探测音频输出设备；sounddevice 缺失时返回空列表。"""
    try:
        import sounddevice as sd
        devices = sd.query_devices()
        return [{"index": i, "name": d.get("name", ""),
                 "channels": d.get("max_output_channels", 0)}
                for i, d in enumerate(devices) if d.get("max_output_channels", 0) > 0]
    except Exception as exc:
        _log.debug("音频设备探测不可用: %s", exc)
        return []


def describe_environment():
    """返回运行环境概况，用于"关于"对话框与日志。"""
    return {
        "platform": os.name,
        "python": "%d.%d" % __import__("sys").version_info[:2],
        "data_dir": paths.app_data_dir(),
        "device_count": len(DEVICE_DB),
        "supports": SUPPORTED_DEVICE_COUNT,
        "timestamp": time.time(),
    }
