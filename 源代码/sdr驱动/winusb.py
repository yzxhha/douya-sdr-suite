# -*- coding: utf-8 -*-
"""Windows USB 设备枚举。

Windows 没有 /sys/bus/usb，pyusb 又要求设备先被换成 libusb/WinUSB 驱动，
而刚插上的 SDR 棒（还挂在厂商驱动或未装驱动状态）恰恰读不到。
因此这里直接读系统自带的 PnP 设备库（WMI Win32_PnPEntity）：
- 不需要第三方库，也不需要管理员权限；
- 覆盖所有已被系统识别出 VID/PID 的 USB 设备（含未装专用驱动的）；
- 用 PowerShell 子进程读取，强制隐藏窗口，避免打包后闪黑框。
"""

import json
import os
import subprocess
import time

from 通用 import logger

_log = logger.get("sdr.winusb")

_CREATE_NO_WINDOW = 0x08000000  # Windows 下启动子进程不弹控制台窗口
_CACHE = {"time": 0.0, "data": []}
_CACHE_TTL = 3.0               # 缓存 3 秒：热插拔轮询不会把 PowerShell 拉爆

# 只取 USB 设备节点，输出压缩 JSON。单条对象也要能变成数组，因此用 @() 包一层。
_PS_SCRIPT = (
    "$ErrorActionPreference='SilentlyContinue';"
    "$d=@(Get-CimInstance Win32_PnPEntity | "
    "Where-Object { $_.PNPDeviceID -like 'USB\\VID_*' } | "
    "Select-Object Name,PNPDeviceID,Status);"
    "ConvertTo-Json -InputObject $d -Compress -Depth 2"
)


def available():
    """当前平台是否支持本枚举通道。"""
    return os.name == "nt"


def _parse_device_id(device_id):
    """从 `USB\\VID_0BDA&PID_2838\\00000001` 里拆出 VID / PID / 序列号。"""
    try:
        parts = str(device_id or "").split("\\")
        if len(parts) < 2:
            return None
        head = parts[1].upper()
        vid = pid = None
        for token in head.split("&"):
            if token.startswith("VID_"):
                vid = int(token[4:8], 16)
            elif token.startswith("PID_"):
                pid = int(token[4:8], 16)
        if vid is None or pid is None:
            return None
        serial = parts[2] if len(parts) > 2 else ""
        return vid, pid, serial
    except (ValueError, IndexError):
        return None


def enumerate_pnp(force=False):
    """返回 [{'vid','pid','serial','product'}...]；任何失败都返回空列表。"""
    if not available():
        return []
    now = time.time()
    if not force and _CACHE["data"] and now - _CACHE["time"] < _CACHE_TTL:
        return list(_CACHE["data"])
    out = []
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", _PS_SCRIPT],
            capture_output=True, timeout=12, creationflags=_CREATE_NO_WINDOW,
        )
        raw = (proc.stdout or b"").decode("utf-8", "ignore").strip()
        if not raw:
            raw = (proc.stdout or b"").decode("gbk", "ignore").strip()
        if not raw:
            _log.debug("PnP 枚举无输出: %s", (proc.stderr or b"")[:200])
            return []
        items = json.loads(raw)
        if isinstance(items, dict):
            items = [items]
    except Exception as exc:  # 缺 PowerShell、超时、JSON 异常都安静降级
        _log.debug("PnP 枚举失败: %s", exc)
        return []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        parsed = _parse_device_id(item.get("PNPDeviceID"))
        if not parsed:
            continue
        vid, pid, serial = parsed
        out.append({
            "vid": vid, "pid": pid,
            "serial": "" if serial.upper().startswith("0") and len(serial) > 8 else serial,
            "product": (item.get("Name") or "").strip(),
        })
    _CACHE["time"] = now
    _CACHE["data"] = out
    return out


def usb_ids():
    """返回 {(vid, pid): 产品名} 映射，便于界面直接展示型号。"""
    table = {}
    for entry in enumerate_pnp():
        table.setdefault((entry["vid"], entry["pid"]), entry.get("product", ""))
    return table
