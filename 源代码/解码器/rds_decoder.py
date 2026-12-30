# -*- coding: utf-8 -*-
"""RDS（RBDS）广播数据解码：块同步、差错校验、0A/2A 组解析。

位级解码是完整可用的；射频前端（57kHz 副载波提取与双相码恢复）为实验性实现，
在弱信号下可能失步，界面上会明确提示。
"""
import numpy as np

# 四种块的偏移字（10 位）
OFFSET_WORDS = {"A": 0b0011111100, "B": 0b0110011000,
                "C": 0b0101101000, "C'": 0b1101011000, "D": 0b0110110100}
OFFSET_BY_VALUE = {v: k for k, v in OFFSET_WORDS.items()}

PTY_TABLE_ZH = {
    0: "无", 1: "新闻", 2: "时事", 3: "信息", 4: "体育", 5: "教育", 6: "戏剧",
    7: "文化", 8: "科学", 9: "综艺", 10: "流行音乐", 11: "摇滚", 12: "轻音乐",
    13: "古典音乐", 14: "其他音乐", 15: "天气预报", 16: "儿童节目", 17: "社会事务",
    18: "宗教", 19: "电话点播", 20: "旅行", 21: "休闲", 22: "爵士", 23: "乡村",
    24: "民族音乐", 25: "老歌", 26: "怀旧", 27: "演出", 28: "测试", 29: "警报",
    30: "紧急", 31: "未定义",
}
PTY_TABLE_EN = {
    0: "None", 1: "News", 2: "Affairs", 3: "Info", 4: "Sport", 5: "Education",
    6: "Drama", 7: "Culture", 8: "Science", 9: "Varied", 10: "Pop Music",
    11: "Rock", 12: "Easy Listening", 13: "Classical", 14: "Other Music",
    15: "Weather", 16: "Children", 17: "Social", 18: "Religion", 19: "Phone In",
    20: "Travel", 21: "Leisure", 22: "Jazz", 23: "Country", 24: "National",
    25: "Oldies", 26: "Nostalgia", 27: "Theatre", 28: "Test", 29: "Alarm",
    30: "Emergency", 31: "Undefined",
}

# RDS 差错校验多项式 x^10+x^8+x^7+x^5+x^4+x^3+1
_RDS_POLY = 0b10110111001


def crc10(data):
    """计算 16 位信息字的 10 位校验字。"""
    reg = int(data) & 0xFFFF
    reg <<= 10
    for i in range(25, 9, -1):
        if reg & (1 << i):
            reg ^= _RDS_POLY << (i - 10)
    return reg & 0x3FF


def build_block(offset, data):
    """构造 26 位块（供编码器与自测使用）：16 位数据 + 10 位校验+偏移。"""
    data = int(data) & 0xFFFF
    word = (data << 10) | (crc10(data) ^ OFFSET_WORDS[offset])
    return [(word >> (25 - i)) & 1 for i in range(26)]


def pty_text(pty, lang="zh"):
    table = PTY_TABLE_EN if lang == "en" else PTY_TABLE_ZH
    try:
        return table.get(int(pty), table[31])
    except (TypeError, ValueError):
        return table[31]


class RDSDecoder:
    """把 1187.5bps 的比特流解成 RDS 组。"""

    def __init__(self):
        self.pi = 0
        self.ps = ["", "", "", ""]
        self.radio_text = ["", "", "", ""]
        self.pty = 0
        self.tp = 0
        self.ta = 0
        self.ms = 0
        self.blocks_synced = 0
        self.groups = 0
        self._buf = []
        self._pending = []
        self.lost = 0

    # ---------- 位流 ----------
    def feed_bits(self, bits):
        """输入 0/1 序列，返回本次新解出的组（字典列表）。"""
        out = []
        for b in np.asarray(bits).ravel():
            self._buf.append(int(b) & 1)
            if len(self._buf) >= 26:
                block = self._buf[:26]
                del self._buf[:26]
                group = self._try_block(block)
                if group:
                    out.append(group)
        return out

    def _try_block(self, block):
        word = 0
        for b in block:
            word = (word << 1) | b
        data = (word >> 10) & 0xFFFF
        check = word & 0x3FF
        offset_val = crc10(data) ^ check
        name = OFFSET_BY_VALUE.get(offset_val)
        if name is None:
            self.lost += 1
            self._pending = []
            return None
        self.blocks_synced += 1
        if name == "A":
            self._pending = [(name, data)]
        else:
            self._pending.append((name, data))
            if len(self._pending) > 4:
                self._pending = self._pending[-4:]
        if name == "D" and len(self._pending) == 4:
            group = self._assemble(self._pending)
            self._pending = []
            return group
        return None

    def _assemble(self, blocks):
        names = [b[0] for b in blocks]
        if names[:3] != ["A", "B", "C"]:
            return None
        a, b, c, d = blocks
        self.pi = a[1]
        group_type = (b[1] >> 12) & 0xF
        version = (b[1] >> 11) & 1
        self.tp = (b[1] >> 10) & 1
        self.pty = (b[1] >> 5) & 0x1F
        self.ta = (b[1] >> 4) & 1
        self.ms = (b[1] >> 3) & 1
        self.groups += 1
        info = {"pi": self.pi, "group": "%d%s" % (group_type, "B" if version else "A"),
                "pty": self.pty, "tp": self.tp, "ta": self.ta, "text": ""}
        if group_type == 0 and version == 0:
            self._parse_0a(b, d, info)
        elif group_type == 2 and version == 0:
            self._parse_2a(b, d, info)
        return info

    def _parse_0a(self, b, d, info):
        seg = b[1] & 0x3
        chars = [chr((d[1] >> 8) & 0xFF), chr(d[1] & 0xFF)]
        if all(32 <= ord(ch) <= 126 for ch in chars):
            self.ps[seg] = "".join(chars)
            info["text"] = "".join(self.ps).strip()
        info["ps"] = "".join(self.ps).strip()
        return info

    def _parse_2a(self, b, d, info):
        seg = b[1] & 0xF
        if 0 <= seg < 4:
            chars = [chr((d[1] >> 8) & 0xFF), chr(d[1] & 0xFF)]
            self.radio_text[seg] = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in chars)
            text = "".join(self.radio_text).rstrip()
            info["text"] = text
            info["radio_text"] = text
        return info

    @property
    def station_name(self):
        return "".join(self.ps).strip()

    @property
    def text(self):
        return "".join(self.radio_text).rstrip()


def encode_group(group_type, version, pi, pty=0, text="", seg=0):
    """把一段文字编码成完整 RDS 组比特（0A 用 PS，2A 用 RadioText）。

    该函数主要供自动化测试与信号发生器使用。
    """
    bits = []
    b = ((group_type & 0xF) << 12) | ((version & 1) << 11) | (1 << 10) | \
        ((pty & 0x1F) << 5) | (seg & 0xF)
    c = 0
    text = (text or "").ljust(2)[:2]
    d = (ord(text[0]) << 8) | ord(text[1])
    bits += build_block("A", pi)
    bits += build_block("B", b)
    bits += build_block("C", c)
    bits += build_block("D", d)
    return bits


def encode_ps(pi, name, pty=0):
    """编码一条台名（8 字符，4 段）。"""
    name = (name or "").ljust(8)[:8]
    bits = []
    for seg in range(4):
        bits += encode_group(0, 0, pi, pty, name[seg * 2:seg * 2 + 2], seg)
    return bits


def encode_radiotext(pi, text, pty=0):
    """编码一条 RadioText（64 字符，按段编码，只编码前 8 字符便于测试）。"""
    text = (text or "").ljust(8)[:8]
    bits = []
    for seg in range(4):
        bits += encode_group(2, 0, pi, pty, text[seg * 2:seg * 2 + 2], seg)
    return bits
