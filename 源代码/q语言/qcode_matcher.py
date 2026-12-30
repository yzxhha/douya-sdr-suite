# -*- coding: utf-8 -*-
"""Q 简语识别与高亮：从守听文字中提取 Q 简语、中文反查推荐。"""
import re

from q语言 import qcode_db

_QCODE_RE = re.compile(r"\bQ[A-Z]{2}\b")


def extract(text):
    """提取文本中出现的合法 Q 简语，返回 [(code, start, end, 释义)]。"""
    if not text:
        return []
    out = []
    for m in _QCODE_RE.finditer(str(text)):
        code = m.group(0)
        item = qcode_db.get(code)
        if item:
            out.append((code, m.start(), m.end(), item["zh"]))
    return out


def highlight(text, token_start="【", token_end="】"):
    """把文本中的 Q 简语用可配置的包裹符标出，供界面高亮显示。"""
    if not text:
        return ""
    hits = extract(text)
    if not hits:
        return str(text)
    result = []
    last = 0
    for code, start, end, _zh in hits:
        result.append(str(text)[last:start])
        result.append("%s%s%s" % (token_start, code, token_end))
        last = end
    result.append(str(text)[last:])
    return "".join(result)


def explain_text(text):
    """把文本中包含的 Q 简语逐条给出释义，返回列表。"""
    return [{"code": c, "zh": zh, "position": (s, e)} for c, s, e, zh in extract(text)]


def recommend(description, limit=5):
    """根据中文描述推荐 Q 简语。"""
    return qcode_db.reverse_search(description, limit)


def sentence_to_qcodes(sentence):
    """把一句常见的中文通信用语转成 Q 简语组合（规则匹配）。"""
    mapping = [
        ("你在哪", "QTH"), ("位置", "QTH"), ("我的位置", "QTH"),
        ("信号强度", "QSA"), ("信号报告", "QSA"), ("干扰", "QRM"),
        ("改频", "QSY"), ("换频率", "QSY"), ("频率", "QRG"),
        ("停止", "QRT"), ("结束", "QRT"), ("时间", "QTR"),
        ("准备好", "QRV"), ("确认", "QSL"), ("收信", "QSL"),
    ]
    found = []
    for key, code in mapping:
        if key in (sentence or "") and code not in found:
            found.append(code)
    return found
