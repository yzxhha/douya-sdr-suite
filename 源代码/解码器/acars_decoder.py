# -*- coding: utf-8 -*-
"""ACARS 航空通信解码：字符奇偶校验、帧字段解析与报文分类。"""
import numpy as np

SOH = 0x01
ETX = 0x03
SYN = 0x16

# 常见报文标签含义（节选）
LABELS = {
    "H1": "位置报告", "5Z": "气象报告", "10": "起飞报告", "11": "着陆报告",
    "12": "发动机数据", "14": "巡航报告", "15": "燃油数据", "16": "维护信息",
    "17": "自由文本", "20": "舱单", "22": "配载", "30": "签派", "44": "滑行数据",
    "80": "自由文本", "Q0": "链路测试",
}


def odd_parity_ok(byte):
    """ACARS 每个字符为 7 位 + 奇校验位。"""
    return bin(int(byte) & 0xFF).count("1") % 2 == 1


def to_text(raw):
    """把 8 位字节流去掉校验位还原成 7 位 ASCII。"""
    out = []
    for b in raw:
        out.append(chr(int(b) & 0x7F))
    return "".join(out)


class ACARSDecoder:
    """ACARS 帧解码器，按帧输出结构化字段。"""

    def __init__(self):
        self.messages = []
        self.errors = 0

    def feed_bytes(self, raw):
        """输入一帧原始字节（可包含 SOH/ETX），返回解析结果或 None。"""
        data = [int(b) & 0xFF for b in np.asarray(raw).ravel()]
        if not data:
            return None
        # 截取 SOH 与 ETX 之间的内容
        if SOH in data:
            data = data[data.index(SOH) + 1:]
        if ETX in data:
            data = data[:data.index(ETX)]
        if len(data) < 12:
            self.errors += 1
            return None
        bad = sum(0 if odd_parity_ok(b) else 1 for b in data)
        text = to_text(data)
        result = self._parse(text)
        result["parity_errors"] = bad
        if bad:
            self.errors += 1
        self.messages.append(result)
        return result

    def _parse(self, text):
        def cut(a, b):
            return text[a:b] if len(text) >= b else text[a:]

        result = {
            "mode": cut(0, 1),
            "registration": cut(1, 8).strip(" ."),
            "ack": cut(8, 9),
            "label": cut(9, 11),
            "label_text": LABELS.get(cut(9, 11), ""),
            "block_id": cut(11, 12),
            "msg_seq": cut(12, 16),
            "flight": cut(16, 22).strip(),
            "text": cut(22, len(text)).strip(" "),
        }
        result["raw"] = text
        return result

    @property
    def last(self):
        return self.messages[-1] if self.messages else None

    def to_rows(self):
        """转换为表格行，供解码面板显示与导出。"""
        return [{"时间": m.get("time", ""), "类型": "ACARS",
                 "呼号": m.get("flight", ""), "内容": "%s %s" % (m.get("label", ""),
                                                               m.get("text", ""))}
                for m in self.messages]


def build_frame(mode="2", registration="B-1234", label="H1", flight="CA1234",
                text="POSITION 39.9N 116.4E"):
    """构造一帧 ACARS 原始字节（供测试与模拟发射），带正确奇校验。"""
    body = "%1s%-7s%s%2s%s%4s%-6s%s" % (
        mode, registration[:7].ljust(7), "A", label[:2].ljust(2), "1",
        "0001", flight[:6].ljust(6), text)
    out = [SOH]
    for ch in body:
        b = ord(ch) & 0x7F
        if bin(b).count("1") % 2 == 0:
            b |= 0x80
        out.append(b)
    out.append(ETX)
    return out
