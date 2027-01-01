# -*- coding: utf-8 -*-
"""SDR 设备识别与扫描。

设计目标：**插上就能被看见**，而不只是认识数据库里那几款。
分三层识别：
1. 已知设备库（VID/PID → 品牌型号、频段、采样率），覆盖主流开源硬件；
2. 型号关键字兜底：VID/PID 未收录，但产品名里带 SDR/RTL/HackRF/Airspy… 的，
   一律识别为"通用 SDR 设备"，交给 SoapySDR / 网卡驱动去尝试打开；
3. 网络设备：rtl_tcp 转发，任何远端无线电都能接进来。

枚举通道：Linux sysfs → pyusb(libusb) → Windows PnP(WMI)。
"""
import os
import time

from 通用 import logger

from sdr驱动 import winusb

_log = logger.get("sdr.scanner")


def _dev(name, driver, vid, pid, tuner, freq, rates, vendor=""):
    """设备库条目构造器，减少重复字段。"""
    return {"name": name, "driver": driver, "vid": vid, "pid": pid, "tuner": tuner,
            "freq": freq, "rates": rates, "vendor": vendor}


_VHF_UHF = (24e6, 1766e6)
_WIDE = (1e6, 6000e6)

# ---------------------------------------------------------------- 设备库
DEVICE_DB = [
    # ---- RTL-SDR 系列（RTL2832U + R820T/R820T2/R828D，VID:PID 多为 0BDA:2838）
    _dev("RTL-SDR Blog V3", "rtlsdr", 0x0BDA, 0x2838, "R820T2", _VHF_UHF, (225001, 3200000)),
    _dev("RTL-SDR Blog V4", "rtlsdr", 0x0BDA, 0x2838, "R828D", _VHF_UHF, (225001, 3200000)),
    _dev("Nooelec NESDR SMArt", "rtlsdr", 0x0BDA, 0x2838, "R820T2", _VHF_UHF, (225001, 3200000)),
    _dev("Nooelec NESDR SMArTee", "rtlsdr", 0x0BDA, 0x2838, "R820T2", _VHF_UHF, (225001, 3200000)),
    _dev("RTL2832U 通用棒", "rtlsdr", 0x0BDA, 0x2832, "R820T", _VHF_UHF, (225001, 3200000)),
    _dev("RTL2832U 裸片（无 Tuner）", "rtlsdr", 0x0BDA, 0x2832, "RTL2832", _VHF_UHF, (225001, 3200000)),
    _dev("RTL2832 电视棒", "rtlsdr", 0x0BDA, 0x2830, "R820T", _VHF_UHF, (225001, 3200000)),
    _dev("Terrratec SDR", "rtlsdr", 0x0CCD, 0x00A9, "R820T", _VHF_UHF, (225001, 3200000)),
    # ---- Airspy
    _dev("Airspy Mini", "airspy", 0x1D50, 0x60A1, "R820T", (24e6, 1700e6), (3000000, 6000000)),
    _dev("Airspy R2", "airspy", 0x1D50, 0x60A1, "R820T2", (24e6, 1700e6), (3000000, 10000000)),
    _dev("Airspy HF+", "airspy", 0x1D50, 0x60C0, "HF+", (500e3, 31e6), (768000, 456000)),
    _dev("Airspy HF+ Discovery", "airspy", 0x1D50, 0x60C1, "HF+ Discovery", (500e3, 31e6), (768000, 456000)),
    # ---- HackRF
    _dev("HackRF One", "hackrf", 0x1D50, 0x6089, "MAX2837", _WIDE, (2000000, 20000000)),
    _dev("HackRF PortaPack", "hackrf", 0x1D50, 0x6089, "MAX2839", _WIDE, (2000000, 20000000)),
    # ---- SDRplay RSP 系列
    _dev("SDRplay RSP1", "sdrplay", 0x1DF7, 0x2500, "RSP1", (500e3, 2000e6), (2000000, 10000000)),
    _dev("SDRplay RSP1A", "sdrplay", 0x1DF7, 0x3000, "RSP1A", (1e6, 2000e6), (2000000, 10000000)),
    _dev("SDRplay RSP2", "sdrplay", 0x1DF7, 0x3001, "RSP2", (1e6, 2000e6), (2000000, 10000000)),
    _dev("SDRplay RSPdx", "sdrplay", 0x1DF7, 0x3020, "RSPdx", (1e6, 2000e6), (2000000, 10000000)),
    _dev("SDRplay RSP 系列（其他型号）", "sdrplay", 0x1DF7, 0x3050, "RSP", (1e6, 2000e6), (2000000, 10000000)),
    # ---- Lime
    _dev("LimeSDR Mini", "lime", 0x0403, 0x6108, "LMS7002M", (10e6, 3500e6), (1000000, 30000000)),
    _dev("LimeSDR USB", "lime", 0x0403, 0x6107, "LMS7002M", (10e6, 3500e6), (1000000, 30000000)),
    # ---- ADALM-PLUTO
    _dev("ADALM-PLUTO (PlutoSDR)", "plutosdr", 0x0456, 0xB673, "AD9363", (70e6, 6000e6), (1000000, 61000000)),
    _dev("PlutoSDR+ (改频版)", "plutosdr", 0x0456, 0xB674, "AD9364", (70e6, 6000e6), (1000000, 61000000)),
    # ---- bladeRF
    _dev("bladeRF x40/x115", "bladerf", 0x2CF0, 0x5250, "LMS6002D", (300e6, 3800e6), (1000000, 40000000)),
    _dev("bladeRF 2.0 micro", "bladerf", 0x2CF0, 0x5261, "AD9361", (70e6, 6000e6), (1000000, 61440000)),
    # ---- Funcube / SoftRock / 声卡类
    _dev("Funcube Dongle Pro+", "funcube", 0x04D8, 0xFB31, "FCD", (150e3, 1900e6), (48000, 192000)),
    _dev("SoftRock / FTDI 中频输出", "soundcard", 0x0403, 0x6010, "SoftRock", (150e3, 30e6), (48000, 192000)),
    _dev("FTDI 双通道 SDR 接口", "soundcard", 0x0403, 0x6014, "FTDI", (150e3, 30e6), (48000, 192000)),
    # ---- USRP / Ettus
    _dev("Ettus USRP B200", "soapy", 0x2500, 0x0020, "AD9364", (70e6, 6000e6), (1000000, 56000000)),
    _dev("Ettus USRP B210", "soapy", 0x2500, 0x0021, "AD9361", (70e6, 6000e6), (1000000, 56000000)),
    # ---- 高速采样器（RX888 等走 FX3）
    _dev("FX3 高速采样器（RX888 等）", "soapy", 0x04B4, 0x00F3, "FX3", (1e6, 32000000), (1000000, 64000000)),
    _dev("FX2 采样器 / 通用 SDR 前端", "soapy", 0x04B4, 0x8613, "FX2", (1e6, 1000e6), (1000000, 20000000)),
]

# 产品名里出现这些关键字，就当成 SDR / 无线电设备收进列表（即使 VID/PID 未收录）
SDR_KEYWORDS = ("SDR", "RTL", "HACKRF", "AIRSPY", "SDRPLAY", "RSP", "LIME", "PLUTO",
                "ADALM", "BLADERF", "FUNCUBE", "FCD", "USRP", "ETTUS", "SOFTROCK",
                "RX888", "KIWI", "AFEDRI", "SDR#,", "SDR++", "GQRX", "ELAD", "WINRADIO",
                "FLEX", "ICOM", "YAESU", "KENWOOD", "REALTEK", "R828", "R820")

DRIVERS = ("rtlsdr", "rtl_tcp", "airspy", "hackrf", "sdrplay", "lime", "plutosdr",
           "bladerf", "funcube", "soapy", "soundcard", "mock")

SUPPORTED_DEVICE_COUNT = len(DEVICE_DB)


class DeviceInfo:
    """一台已识别设备的信息。"""

    __slots__ = ("name", "driver", "serial", "vid", "pid", "tuner", "freq", "rates",
                 "product", "mock", "host", "port", "interface", "note")

    def __init__(self, name="", driver="", serial="", vid=0, pid=0, tuner="",
                 freq=(0, 0), rates=(0, 0), product="", mock=False,
                 host="", port=0, interface="usb", note=""):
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
        self.host = host or ""
        self.port = int(port or 0)
        self.interface = interface or "usb"
        self.note = note or ""

    @property
    def key(self):
        """设备唯一标识：网络设备按地址，本地设备优先序列号，其次 VID:PID。"""
        if self.interface in ("network", "tcp"):
            return "rtl_tcp-%s:%d" % (self.host, self.port)
        if self.serial:
            return "%s-%s" % (self.driver, self.serial)
        return "%s-%04x%04x" % (self.driver or "unknown", self.vid, self.pid)

    def label(self):
        if self.interface in ("network", "tcp"):
            return self.name
        if self.serial:
            return "%s (%s)" % (self.name, self.serial)
        return self.name

    def band_text(self):
        """频段文本，供设备选择列表展示。"""
        lo, hi = self.freq
        if hi <= 0:
            return "-"
        if hi >= 1e9:
            return "%.0f MHz – %.2f GHz" % (lo / 1e6, hi / 1e9)
        return "%.1f – %.1f MHz" % (lo / 1e6, hi / 1e6)

    def to_dict(self):
        return {
            "name": self.name, "driver": self.driver, "serial": self.serial,
            "vid": "%04x" % self.vid, "pid": "%04x" % self.pid, "tuner": self.tuner,
            "min_freq": self.freq[0], "max_freq": self.freq[1], "mock": self.mock,
            "host": self.host, "port": self.port, "interface": self.interface,
        }

    def __repr__(self):
        return "<DeviceInfo %s %s %04x:%04x>" % (self.name, self.driver, self.vid, self.pid)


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
    text = (product or "").upper()
    if text:
        # 先用 tuner 型号，再用产品名关键字，尽量命中同一 VID/PID 下的具体型号
        for c in cands:
            tuner = c["tuner"].upper()
            if tuner and tuner in text:
                chosen = c
                break
        else:
            for c in cands:
                token = c["name"].upper().split()[0]
                if token and token in text:
                    chosen = c
                    break
    return DeviceInfo(chosen["name"], chosen["driver"], "", vid, pid,
                      chosen["tuner"], chosen["freq"], chosen["rates"], product)


def identify_generic(vid, pid, product=""):
    """未收录 VID/PID 时的兜底识别：产品名像 SDR 就收，频段按宽带硬件给最宽范围。"""
    text = (product or "").upper()
    if not text:
        return None
    if not any(k in text for k in SDR_KEYWORDS):
        return None
    return DeviceInfo(
        name="%s（通用 SDR 设备）" % product.strip(),
        driver="auto", vid=vid, pid=pid, tuner="通用", freq=(1e6, 6000e6),
        rates=(225001, 20000000), product=product,
        note="型号未收录，将尝试 SoapySDR 通用驱动",
    )


# ---------------------------------------------------------------- 枚举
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
    for channel in (_enum_usb_sysfs, _enum_usb_pyusb,
                    winusb.enumerate_pnp if winusb.available() else None):
        if channel is None:
            continue
        try:
            entries = channel()
        except Exception as exc:
            _log.warning("USB 枚举通道 %s 失败: %s", getattr(channel, "__name__", channel), exc)
            continue
        if entries:
            return entries
    return []


# ---------------------------------------------------------------- 扫描
def network_device(host, port=1234, name=""):
    """构造一台 rtl_tcp 网络设备（远端无线电，走 TCP 共享）。"""
    host = str(host or "127.0.0.1").strip()
    try:
        port = int(port or 1234)
    except (TypeError, ValueError):
        port = 1234
    return DeviceInfo(
        name=name or ("RTL-TCP 网络设备 %s:%d" % (host, port)),
        driver="rtl_tcp", serial="%s:%d" % (host, port), host=host, port=port,
        tuner="远端硬件", freq=(24e6, 1766e6), rates=(225001, 3200000),
        interface="network", product="rtl_tcp",
    )


def mock_device():
    """内置模拟设备：没有真实硬件时保证软件可完整演示与自测。"""
    return DeviceInfo("模拟SDR设备（用于演示与自测）", "mock", "MOCK-0001", 0x1234, 0x5678,
                      "虚拟", (0.0, 1766e6), (48000, 20000000), "Douya Mock", True)


def scan_devices(usb_entries=None, include_mock=True, include_network=True):
    """扫描并识别设备，返回 DeviceInfo 列表。

    真实设备在前，网络设备其次，模拟设备最后；真实设备存在时不再补模拟设备，
    这样用户看到的是"真实可用"，而不是被模拟设备淹没。
    """
    entries = usb_entries if usb_entries is not None else enumerate_usb()
    found = []
    seen = set()
    for e in entries or []:
        if not isinstance(e, dict):
            continue
        vid = e.get("vid", 0) or 0
        pid = e.get("pid", 0) or 0
        product = e.get("product", "") or ""
        info = identify(vid, pid, product)
        if info is None:
            info = identify_generic(vid, pid, product)
        if info is None:
            _log.debug("未识别 USB 设备 %04x:%04x %s", int(vid), int(pid), product)
            continue
        info.serial = e.get("serial", "") or ""
        if info.key in seen:
            continue
        seen.add(info.key)
        found.append(info)
    real = len(found)
    if include_network:
        net = network_device("127.0.0.1", 1234)
        if net.key not in seen:
            found.append(net)
    if not real and include_mock:
        found.append(mock_device())
    return found


def supported_summary():
    """设备库概览：品牌分组 + 总数，供"关于"对话框与设备面板说明。"""
    groups = {}
    for d in DEVICE_DB:
        vendor = d["vendor"] or d["name"].split()[0]
        groups[vendor] = groups.get(vendor, 0) + 1
    return {"total": len(DEVICE_DB), "groups": groups,
            "drivers": list(DRIVERS)}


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
        "device_count": len(DEVICE_DB),
        "supports": SUPPORTED_DEVICE_COUNT,
        "timestamp": time.time(),
    }
