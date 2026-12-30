# -*- coding: utf-8 -*-
"""POCSAG 寻呼解码（512/1200/2400bps）：BCH(31,21) 纠错 + 批次解析。

输出地址（RIC）、功能位、消息类型（数字/字母）与文本内容。
"""
import numpy as np

SYNC_WORD = 0x7CD215D8
IDLE_WORD = 0x7A89C197
BCH_POLY = 0x769  # x^10+x^9+x^8+x^6+x^5+x^3+1
CW_PER_BATCH = 16
FRAMES_PER_BATCH = 8

# 数字寻呼的简化码表
_NUMERIC = {10: " ", 11: "-", 12: "*", 13: "U", 14: "(", 15: ")"}


def bch_check(info21):
    """计算 21 位信息对应的 10 位 BCH 校验。"""
    reg = (int(info21) & 0x1FFFFF) << 10
    for i in range(30, 9, -1):
        if reg & (1 << i):
            reg ^= BCH_POLY << (i - 10)
    return reg & 0x3FF


def make_codeword(flag, data20):
    """构造 32 位 POCSAG 码字（含 BCH 校验与偶校验位）。"""
    info21 = ((int(flag) & 1) << 20) | (int(data20) & 0xFFFFF)
    check = bch_check(info21)
    word = (info21 << 11) | (check << 1)
    parity = bin(info21).count("1") ^ bin(check).count("1")
    return word | (parity & 1)


def decode_codeword(word):
    """解码 32 位码字，返回 (flag, data20, ok)。最多纠正 2 比特错误。"""
    word = int(word) & 0xFFFFFFFF
    info21 = (word >> 11) & 0x1FFFFF
    check = (word >> 1) & 0x3FF
    syndrome = ((info21 << 10) | check)
    if _syndrome(syndrome) == 0:
        return (info21 >> 20) & 1, info21 & 0xFFFFF, True
    # 暴力纠正 1~2 比特错误（BCH(31,21) 具有 t=2 能力）
    for i in range(31):
        cand = syndrome ^ (1 << i)
        if _syndrome(cand) == 0:
            info21 = (cand >> 10) & 0x1FFFFF
            return (info21 >> 20) & 1, info21 & 0xFFFFF, True
    for i in range(31):
        for j in range(i + 1, 31):
            cand = syndrome ^ (1 << i) ^ (1 << j)
            if _syndrome(cand) == 0:
                info21 = (cand >> 10) & 0x1FFFFF
                return (info21 >> 20) & 1, info21 & 0xFFFFF, True
    return None, None, False


def _syndrome(value):
    reg = int(value) & 0x7FFFFFFF
    for i in range(30, 9, -1):
        if reg & (1 << i):
            reg ^= BCH_POLY << (i - 10)
    return reg & 0x3FF


class POCSAGDecoder:
    """位流输入的 POCSAG 解码器。"""

    def __init__(self, baud=1200):
        self.baud = int(baud)
        self._bits = []
        self.messages = []
        self.errors = 0
        self.pages = 0

    def reset(self):
        self._bits = []

    def feed_bits(self, bits):
        """输入 0/1 序列，返回本次新解出的消息列表。"""
        self._bits.extend(int(b) & 1 for b in np.asarray(bits).ravel())
        return self._drain()

    def _drain(self):
        out = []
        limit = 64  # 最多保留 64 比特用于寻找同步字，避免无限增长
        while True:
            sync_idx = self._find_sync()
            if sync_idx is None:
                if len(self._bits) > limit:
                    del self._bits[:len(self._bits) - limit]
                return out
            del self._bits[:sync_idx + 32]
            if len(self._bits) < CW_PER_BATCH * 32:
                return out
            batch = self._bits[:CW_PER_BATCH * 32]
            del self._bits[:CW_PER_BATCH * 32]
            out.extend(self._parse_batch(batch))

    def _find_sync(self):
        n = len(self._bits)
        if n < 32:
            return None
        sync_bits = [(SYNC_WORD >> (31 - i)) & 1 for i in range(32)]
        for start in range(0, n - 31):
            if self._bits[start:start + 32] == sync_bits:
                return start
        return None

    def _parse_batch(self, bits):
        words = []
        for i in range(CW_PER_BATCH):
            w = 0
            for b in bits[i * 32:(i + 1) * 32]:
                w = (w << 1) | b
            words.append(w)
        out = []
        current = None
        for idx, word in enumerate(words):
            if word == IDLE_WORD:
                if current:
                    out.append(current)
                    current = None
                continue
            frame = idx // 2
            flag, data20, ok = decode_codeword(word)
            if not ok:
                self.errors += 1
                if current:
                    out.append(current)
                    current = None
                continue
            if flag == 0:
                if current:
                    out.append(current)
                addr_field = data20 >> 2
                func = data20 & 0x3
                ric = (addr_field << 3) | (frame & 0x7)
                current = {"address": ric, "function": func,
                           "type": "alpha" if func == 3 else "numeric",
                           "bits": [], "text": "", "frame": frame}
                self.pages += 1
            else:
                if current is None:
                    # 没有地址码字的孤立消息，丢弃
                    continue
                current["bits"].extend(int(b) for b in
                                       format(data20, "020b"))
        if current:
            out.append(current)
        for msg in out:
            msg["text"] = self._bits_to_text(msg)
            self.messages.append(msg)
        return out

    @staticmethod
    def _bits_to_text(msg):
        bits = msg["bits"]
        if msg["type"] == "alpha":
            chars = []
            for i in range(0, len(bits) - 6, 7):
                val = 0
                for b in bits[i:i + 7]:
                    val = (val << 1) | b
                if 32 <= val <= 126:
                    chars.append(chr(val))
            return "".join(chars).strip()
        chars = []
        for i in range(0, len(bits) - 3, 4):
            val = 0
            for b in bits[i:i + 4]:
                val = (val << 1) | b
            if 0 <= val <= 9:
                chars.append(str(val))
            elif val in _NUMERIC:
                chars.append(_NUMERIC[val])
        return "".join(chars)

    @property
    def last(self):
        return self.messages[-1] if self.messages else None


def build_batch(address, message, func=3, numeric=False):
    """构造一个包含单条寻呼的完整批次比特流（供测试与模拟发射使用）。

    address 为 RIC（整数），message 为字符串。
    """
    addr_field = (int(address) >> 3) & 0x3FFFF
    words = [make_codeword(0, (addr_field << 2) | (0 if numeric else 3))]
    if numeric:
        payload_bits = ""
        for ch in (message or ""):
            payload_bits += format(int(ch), "04b")
    else:
        payload_bits = "".join(format(ord(c), "07b") for c in (message or ""))
    payload_bits = payload_bits[:20 * (CW_PER_BATCH - 1)]
    while len(payload_bits) < 20:
        payload_bits += "1"
    for i in range(0, len(payload_bits), 20):
        chunk = payload_bits[i:i + 20]
        if len(chunk) < 20:
            chunk += "1" * (20 - len(chunk))
        words.append(make_codeword(1, int(chunk, 2)))
    while len(words) < CW_PER_BATCH:
        words.append(IDLE_WORD)
    bits = [(SYNC_WORD >> (31 - i)) & 1 for i in range(32)]
    for w in words[:CW_PER_BATCH]:
        bits += [(w >> (31 - i)) & 1 for i in range(32)]
    return bits
