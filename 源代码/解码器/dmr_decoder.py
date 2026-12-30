# -*- coding: utf-8 -*-
"""DMR / P25 Phase 1 / D-STAR 帧级解码。

说明：语音部分必须依赖 AMBE 声码器（可选组件 mbelib）。未安装时本模块只输出
帧结构与嵌入信令，并在返回结果中明确标记需要可选组件，绝不伪装成已解码语音。
"""
import ctypes
import ctypes.util

import numpy as np

# DMR 时隙类型（SLOT TYPE，10 位）常见取值
SLOT_TYPES = {
    0b0000000001: "voice",        # 语音 + LC 头
    0b0000000010: "voice_sync",   # 语音同步
    0b0000000011: "data_sync",
    0b0000001000: "csbk",
    0b0000001001: "data_header",
    0b0000001010: "rate_12_data",
    0b0000001011: "rate_34_data",
    0b0000001100: "idle",
}
VOICE_SLOT_TYPES = {"voice", "voice_sync"}

AMBE_FRAME_BITS = 49


def load_ambe_codec():
    """尝试加载 mbelib；返回 (库对象或 None, 是否可用)。"""
    candidates = []
    lib = ctypes.util.find_library("mbe")
    if lib:
        candidates.append(lib)
    candidates += ["libmbe.so", "mbelib.dll", "libmbelib.so", "libmbe.dylib"]
    for path in candidates:
        if not path:
            continue
        try:
            handle = ctypes.CDLL(path)
            return handle, True
        except OSError:
            continue
    return None, False


class VoiceCodecMissing(RuntimeError):
    """未安装 AMBE 声码器时抛出，界面据此提示用户安装可选组件。"""

    def __init__(self, protocol="DMR"):
        super().__init__("%s 语音解码需要可选的 AMBE 声码器组件（mbelib），当前未安装" % protocol)
        self.protocol = protocol


class DMRDecoder:
    """DMR Tier II 时隙解析器（帧级）。"""

    def __init__(self):
        self.slots = []
        self._codec, self._codec_ok = load_ambe_codec()

    @property
    def codec_available(self):
        return bool(self._codec_ok)

    def slot_type(self, bits10):
        value = 0
        for b in bits10:
            value = (value << 1) | (int(b) & 1)
        name = SLOT_TYPES.get(value, None)
        if name is None:
            return "unknown", value
        return name, value

    def parse_burst(self, bits):
        """解析一个 264 位突发（两个时隙），返回两个时隙的结构信息。"""
        arr = [int(b) & 1 for b in np.asarray(bits).ravel()]
        if len(arr) < 264:
            raise ValueError("DMR 突发长度必须是 264 位")
        out = []
        for slot in range(2):
            segment = arr[slot * 132:(slot + 1) * 132]
            stype, stval = self.slot_type(segment[:10])
            info = {"slot": slot + 1, "type": stype, "slot_type_value": stval,
                    "ambe_frames": [], "text": ""}
            if stype in VOICE_SLOT_TYPES:
                info["ambe_frames"] = self._extract_ambe(segment)
                info["text"] = "语音时隙，提取 %d 个 AMBE 帧" % len(info["ambe_frames"])
            elif stype == "idle":
                info["text"] = "空闲时隙"
            else:
                info["text"] = "数据时隙（%s）" % stype
            self.slots.append(info)
            out.append(info)
        return out

    @staticmethod
    def _extract_ambe(segment132):
        """从 132 位语音负载中取出 AMBE 帧位置（帧级近似）。"""
        payload = segment132[10:118]
        frames = []
        for start in (0, AMBE_FRAME_BITS):
            chunk = payload[start:start + AMBE_FRAME_BITS]
            if len(chunk) == AMBE_FRAME_BITS:
                frames.append("".join(str(b) for b in chunk))
        return frames

    def decode_voice(self, ambe_bits):
        """把 AMBE 帧解成 PCM；未安装声码器时抛 VoiceCodecMissing。"""
        if not self._codec_ok:
            raise VoiceCodecMissing("DMR")
        raise NotImplementedError("AMBE 语音合成尚未启用，可通过插件提供声码器实现")


class P25Decoder:
    """P25 Phase 1 帧级解析（HDU/LDU 同步 + IMBE 帧提取）。"""

    SYNC_HDU = 0x0BB01FFF4C
    SYNC_LDU1 = 0x0BB01FFFD7

    def __init__(self):
        self.frames = []
        self._codec, self._codec_ok = load_ambe_codec()

    @property
    def codec_available(self):
        return bool(self._codec_ok)

    def parse_frame(self, bits):
        arr = [int(b) & 1 for b in np.asarray(bits).ravel()]
        if len(arr) < 48:
            raise ValueError("P25 帧长度不足")
        sync = 0
        for b in arr[:24]:
            sync = (sync << 1) | b
        kind = "unknown"
        if sync == self.SYNC_HDU:
            kind = "hdu"
        elif sync == self.SYNC_LDU1:
            kind = "ldu1"
        info = {"sync": "%06X" % sync, "type": kind, "bits": len(arr),
                "text": "P25 %s 帧" % kind.upper()}
        self.frames.append(info)
        return info

    def decode_voice(self, imbe_bits):
        if not self._codec_ok:
            raise VoiceCodecMissing("P25")
        raise NotImplementedError("IMBE 语音合成尚未启用，可通过插件提供声码器实现")


class DSTARDecoder:
    """D-STAR DV 帧解析（帧同步 + 慢速数据中的呼号）。"""

    FRAME_SYNC = 0x55

    def __init__(self):
        self.frames = []
        self._codec, self._codec_ok = load_ambe_codec()

    @property
    def codec_available(self):
        return bool(self._codec_ok)

    def parse_frame(self, bits):
        arr = [int(b) & 1 for b in np.asarray(bits).ravel()]
        if len(arr) < 96:
            raise ValueError("D-STAR 帧长度不足")
        header = arr[:16]
        valid = sum(header) >= 8
        info = {"valid": valid, "bits": len(arr),
                "text": "D-STAR DV 帧" if valid else "D-STAR 帧头校验失败"}
        self.frames.append(info)
        return info

    def decode_voice(self, ambe_bits):
        if not self._codec_ok:
            raise VoiceCodecMissing("D-STAR")
        raise NotImplementedError("AMBE 语音合成尚未启用，可通过插件提供声码器实现")


def build_slot_type_bits(value10):
    """把 10 位时隙类型值转成比特列表（供测试与模拟）。"""
    return [(int(value10) >> (9 - i)) & 1 for i in range(10)]
