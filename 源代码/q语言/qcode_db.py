# -*- coding: utf-8 -*-
"""Q 简语数据库：QRA~QTZ 及常用航空/海上 Q 简语，含中英释义与分类。"""
import html
import os

CATEGORIES = {
    "general": "cat.general",
    "location": "cat.location",
    "signal": "cat.signal",
    "weather": "cat.weather",
    "equipment": "cat.equipment",
    "network": "cat.network",
}

# (代码, 英文原文, 中文含义, 分类, 中文关键词)
_RAW = [
    ("QRA", "What is the name of your station?", "你台站的名称是什么？", "general", "名称 台站"),
    ("QRB", "How far are you from my station?", "你台站离我台站多远？", "location", "距离 多远"),
    ("QRC", "What is the charge for the service?", "服务费用是多少？", "network", "费用 收费"),
    ("QRD", "Where are you bound and where are you from?", "你前往何处、来自何处？", "location", "目的地 出发地"),
    ("QRE", "What is your estimated time of arrival?", "你预计何时抵达？", "location", "预计 抵达 时间"),
    ("QRF", "Are you returning to port?", "你是否返回港口？", "location", "返回 港口"),
    ("QRG", "Will you tell me my exact frequency?", "请告诉我我的准确频率。", "signal", "频率 精确"),
    ("QRH", "Does my frequency vary?", "我的频率是否漂移？", "signal", "频率 漂移"),
    ("QRI", "How is the tone of my transmission?", "我的发射音调如何？", "signal", "音调 音质"),
    ("QRJ", "Are you receiving my calls?", "你收到我的呼叫了吗？", "signal", "呼叫 收到"),
    ("QRK", "What is the readability of my signals?", "我的信号可读性如何？", "signal", "可读性 信号"),
    ("QRL", "Are you busy?", "你忙吗？", "general", "忙"),
    ("QRM", "Are you being interfered with?", "你是否受到人为干扰？", "signal", "人为干扰 干扰"),
    ("QRN", "Are you troubled by static?", "你是否受到天电干扰？", "signal", "天电 静电 干扰"),
    ("QRO", "Shall I increase transmitter power?", "要增加发射功率吗？", "equipment", "功率 增加"),
    ("QRP", "Shall I decrease transmitter power?", "要降低发射功率吗？", "equipment", "功率 降低 小功率"),
    ("QRQ", "Shall I send faster?", "要发得更快吗？", "general", "快 速度"),
    ("QRR", "Are you ready for automatic operation?", "你准备好自动工作了吗？", "equipment", "自动 工作"),
    ("QRS", "Shall I send more slowly?", "要发得更慢吗？", "general", "慢 速度"),
    ("QRT", "Shall I stop sending?", "要停止发送吗？", "general", "停止 关机"),
    ("QRU", "Have you anything for me?", "你有事要交给我吗？", "general", "消息 待发"),
    ("QRV", "Are you ready?", "你准备好了吗？", "general", "准备"),
    ("QRW", "Shall I inform ... that you are calling?", "要我通知对方你在呼叫吗？", "network", "通知 转告"),
    ("QRX", "When will you call me again?", "你何时再呼叫？", "general", "稍等 再呼叫"),
    ("QRY", "What is my sequence number?", "我的序号是多少？", "network", "序号 编号"),
    ("QRZ", "Who is calling me?", "谁在呼叫？", "general", "谁 呼叫"),
    ("QSA", "What is the strength of my signals?", "我的信号强度是多少？", "signal", "强度 电平"),
    ("QSB", "Are my signals fading?", "我的信号是否衰落？", "signal", "衰落 起伏"),
    ("QSC", "Are you a coast station?", "你是海岸电台吗？", "network", "海岸 岸台"),
    ("QSD", "Is my keying defective?", "我的键控有缺陷吗？", "equipment", "键控 电键"),
    ("QSE", "What is the estimated drift of the station?", "估计的漂流距离是多少？", "location", "漂流 偏差"),
    ("QSF", "Is automatic operation available?", "可以使用自动工作吗？", "equipment", "自动"),
    ("QSG", "Shall I send messages in groups?", "要成组发送电报吗？", "network", "成组 电报"),
    ("QSH", "Can you receive on ... kHz?", "你能在指定频率收听吗？", "signal", "收听 频率"),
    ("QSI", "Shall I continue sending?", "要我继续发送吗？", "general", "继续"),
    ("QSJ", "What is the charge to be collected?", "应收费用是多少？", "network", "费用 计费"),
    ("QSK", "Can you hear me between your signals?", "在我发射间隙你能听到我吗？", "signal", "间隙 打断"),
    ("QSL", "Can you acknowledge receipt?", "你能给我收信确认吗？", "network", "确认 卡片"),
    ("QSM", "Shall I repeat the last message?", "要我重发上一条电报吗？", "network", "重发 重复"),
    ("QSN", "Did you hear me?", "你听到我了吗？", "signal", "听到"),
    ("QSO", "Can you communicate with ... directly?", "你能与他直接通联吗？", "network", "通联 联络"),
    ("QSP", "Will you relay to ...?", "你能为我转达吗？", "network", "转达 中转"),
    ("QSQ", "Is there a doctor on board?", "船上有医生吗？", "general", "医生 医疗"),
    ("QSR", "Shall I repeat the call on ... kHz?", "要在指定频率重复呼叫吗？", "network", "重复 呼叫"),
    ("QSS", "What working frequency will you use?", "你使用什么工作频率？", "signal", "工作频率"),
    ("QST", "Broadcast to all stations", "广播给所有电台（通播）", "network", "广播 通播"),
    ("QSU", "Shall I send on ... kHz?", "要在指定频率发送吗？", "signal", "发送 频率"),
    ("QSV", "Shall I send a series of V's?", "要发送一串调谐信号吗？", "signal", "调谐 V"),
    ("QSW", "Will you send on ... kHz?", "你要在指定频率发送吗？", "signal", "发送"),
    ("QSX", "Will you listen on ... kHz for ...?", "你能在指定频率守听吗？", "signal", "守听"),
    ("QSY", "Shall I change frequency?", "要改变频率吗？", "signal", "改频 换频"),
    ("QSZ", "Shall I send each word twice?", "要每字发两遍吗？", "general", "两遍 重复"),
    ("QTA", "Shall I cancel message number ...?", "要取消指定编号的电报吗？", "network", "取消 电报"),
    ("QTB", "Do you agree with my counting?", "你同意我的计数吗？", "network", "计数 字数"),
    ("QTC", "How many messages have you to send?", "你有多少电报要发？", "network", "电报 数量"),
    ("QTD", "Did ... receive the distress?", "对方收到求救信号了吗？", "network", "求救 遇险"),
    ("QTE", "What is my true bearing from you?", "我相对你的真方位是多少？", "location", "真方位 方位"),
    ("QTF", "Will you give me my position?", "你能给我定位吗？", "location", "定位 测向"),
    ("QTG", "Will you transmit a call sign on ... kHz?", "你能否在指定频率发呼号？", "signal", "呼号 发送"),
    ("QTH", "What is your location?", "你的位置在哪里？", "location", "位置 地点 坐标"),
    ("QTI", "What is your true course?", "你的真航向是多少？", "location", "航向 真"),
    ("QTJ", "What is your speed?", "你的速度是多少？", "location", "速度 航速"),
    ("QTK", "What is your aircraft position?", "你的飞机位置在哪？", "location", "飞机 位置"),
    ("QTL", "What is your true heading?", "你的真航向是多少？", "location", "航向"),
    ("QTM", "What is your magnetic heading?", "你的磁航向是多少？", "location", "磁航向"),
    ("QTN", "At what time did you depart?", "你何时离开的？", "location", "离开 时间"),
    ("QTO", "Have you left dock?", "你已离开码头了吗？", "location", "码头 离开"),
    ("QTR", "What is the correct time?", "准确时间是多少？", "general", "时间 对时"),
    ("QTS", "Will you send your call sign for tuning?", "请发呼号供调谐/测向。", "signal", "调谐 呼号"),
    ("QTU", "What are the hours your station is open?", "你台站的开放时间？", "equipment", "开放 值班"),
    ("QTV", "Shall I stand guard on ... kHz?", "要在指定频率守听吗？", "signal", "守听 值守"),
    ("QTW", "What is the condition of survivors?", "幸存者情况如何？", "general", "幸存 救援"),
    ("QTX", "Will you keep watch?", "你要保持守听吗？", "signal", "守听"),
    ("QTY", "Are you proceeding to the station?", "你正在前往该台站吗？", "location", "前往"),
    ("QTZ", "Are you continuing the search?", "你继续搜索吗？", "general", "搜索"),
    ("QUA", "Have you news of ...?", "你有关于某台的消息吗？", "network", "消息 询问"),
    ("QUB", "Can you give me bearing/height/speed of ...?", "能否给出方位/高度/速度？", "location", "方位 高度 速度"),
    ("QUD", "Have you received the urgency signal?", "你收到紧急信号了吗？", "network", "紧急 信号"),
    ("QUF", "Have you received the distress signal?", "你收到求救信号了吗？", "network", "求救 遇险"),
    ("QUI", "What is your call sign?", "你的呼号是什么？", "general", "呼号 身份"),
    ("QUJ", "Will you indicate the true bearing and time?", "请指示真方位与时间差。", "location", "真方位 时间"),
    ("QUM", "May I resume normal working?", "可以恢复正常工作吗？", "general", "恢复 工作"),
    ("QUN", "What is the position of vessels near me?", "附近船舶的位置？", "location", "船舶 附近"),
    ("QUO", "Shall I search for aircraft or ship?", "要我搜索飞机或船舶吗？", "network", "搜索 飞机"),
    ("QUP", "What is your position?", "你的位置在哪里？", "location", "位置"),
    ("QUR", "Have you received distress and assisted?", "你收到求救并已救助了吗？", "network", "救助 遇险"),
    ("QUS", "Have you sighted survivors?", "你看到幸存者了吗？", "general", "幸存者 目击"),
    ("QUT", "Is the position marked?", "位置已标记了吗？", "location", "标记 位置"),
    ("QUU", "Shall I guide the vessel/aircraft?", "要我引导船舶/飞机吗？", "network", "引导 导航"),
    ("QUW", "What is the situation in your area?", "你所在区域情况如何？", "general", "区域 情况"),
    ("QUX", "Are there any emergency messages?", "有任何紧急电报吗？", "network", "紧急 电报"),
    ("QNH", "What is the altimeter setting (QNH)?", "高度表拨正值（QNH）是多少？", "weather", "高度表 气压 QNH"),
    ("QFE", "What is the field elevation pressure (QFE)?", "场压（QFE）是多少？", "weather", "场压 QFE"),
    ("QDM", "What is my magnetic heading to you?", "我飞向你的磁航向是多少？", "location", "磁航向 QDM"),
    ("QDR", "What is my magnetic bearing from you?", "我相对你的磁方位是多少？", "location", "磁方位 QDR"),
    ("QTE", "What is my true bearing from you?", "我相对你的真方位是多少？", "location", "真方位 QTE"),
    ("QFU", "What is the runway in use?", "使用的是哪条跑道？", "location", "跑道 QFU"),
    ("QBB", "What is the height of cloud base?", "云底高度是多少？", "weather", "云底 云高"),
    ("QBA", "What is the visibility?", "能见度是多少？", "weather", "能见度"),
    ("QAM", "What is the meteorological report?", "气象报告是什么？", "weather", "气象 报告"),
    ("QAN", "What is the wind direction and speed?", "风向风速是多少？", "weather", "风向 风速"),
    ("QAO", "What is the runway surface condition?", "跑道道面状况如何？", "weather", "跑道 道面"),
    ("QCE", "What is the ceiling?", "云幕高度是多少？", "weather", "云幕"),
    ("QCF", "What is the cloud amount?", "云量是多少？", "weather", "云量"),
    ("QCH", "Is the aerodrome open?", "机场开放吗？", "equipment", "机场 开放"),
    ("QCS", "What is the surface wind?", "地面风如何？", "weather", "地面风"),
    ("QCX", "What is your QTH locator?", "你的网格定位是什么？", "location", "网格 定位 梅登黑德"),
    ("QDF", "What is my direction finding class?", "我的测向等级是多少？", "signal", "测向"),
    ("QDL", "Will you give me bearings?", "你能给我方位序列吗？", "location", "方位序列"),
    ("QDP", "Will you accept control of ...?", "你接受对某台的控制吗？", "network", "控制 转接"),
    ("QFA", "What is the weather forecast?", "天气预报是什么？", "weather", "预报 天气"),
]

QCODES = [
    {"code": c, "en": e, "zh": z, "category": cat, "keywords": kw}
    for c, e, z, cat, kw in _RAW
]


def _normalize(text):
    return (text or "").strip().upper()


def get(code):
    """按代码查询，返回字典或 None。"""
    code = _normalize(code)
    for item in QCODES:
        if item["code"] == code:
            return dict(item)
    return None


def search(text, limit=20):
    """在代码与释义中模糊搜索。"""
    text = (text or "").strip()
    if not text:
        return []
    up = text.upper()
    out = []
    for item in QCODES:
        if up in item["code"] or text in item["zh"] or text.lower() in item["en"].lower() \
                or text in item["keywords"]:
            out.append(dict(item))
            if len(out) >= limit:
                break
    return out


def by_category(category):
    if not category or category == "all":
        return [dict(i) for i in QCODES]
    return [dict(i) for i in QCODES if i["category"] == category]


def reverse_search(description, limit=5):
    """中文描述反查最匹配的 Q 简语，按关键词命中数排序。"""
    desc = (description or "").strip()
    if not desc:
        return []
    scored = []
    for item in QCODES:
        score = 0
        for kw in item["keywords"].split():
            if kw and kw in desc:
                score += 2
        for ch in set(desc):
            if ch in item["zh"]:
                score += 1
        if score:
            scored.append((score, item))
    scored.sort(key=lambda x: (-x[0], x[1]["code"]))
    return [dict(i) for _, i in scored[:limit]]


def export_html(path, items=None):
    """导出 Q 简语速查表 HTML，返回写入路径。"""
    rows = items or QCODES
    if not path:
        raise ValueError("导出路径不能为空")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    body = []
    for item in rows:
        body.append("<tr><td class='c'>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
                    % (html.escape(item["code"]), html.escape(item["zh"]),
                       html.escape(item["en"]), html.escape(CATEGORIES.get(item["category"], ""))))
    doc = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>Q 简语速查表 - 豆芽SDR全功能套件</title>
<style>
body{font-family:"Microsoft YaHei",sans-serif;background:#12161c;color:#e6e6e6;padding:24px}
h1{font-size:20px}
table{border-collapse:collapse;width:100%%;font-size:13px}
th,td{border:1px solid #2c3440;padding:6px 8px;text-align:left}
th{background:#1d2530}
td.c{font-weight:700;color:#5ac8fa;width:70px}
tr:nth-child(even){background:#161b22}
</style></head><body>
<h1>Q 简语速查表 / Q-Code Cheatsheet</h1>
<table><tr><th>代码</th><th>中文含义</th><th>英文原文</th><th>分类键</th></tr>
%s
</table></body></html>""" % "\n".join(body)
    with open(path, "w", encoding="utf-8") as f:
        f.write(doc)
    return path


def export_pdf(path, items=None):
    """导出 PDF 速查表（依赖 matplotlib，使用系统可用中文字体）。"""
    rows = items or QCODES
    if not path:
        raise ValueError("导出路径不能为空")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    try:
        import matplotlib
        matplotlib.use("Agg")
        from matplotlib.backends.backend_pdf import PdfPages
        import matplotlib.pyplot as plt
        from matplotlib import font_manager
    except ImportError as exc:
        raise RuntimeError("导出 PDF 需要 matplotlib") from exc
    cjk = None
    for name in ("Noto Sans CJK SC", "Noto Sans CJK JP", "WenQuanYi Zen Hei",
                 "SimHei", "Microsoft YaHei", "PingFang SC", "Source Han Sans SC"):
        try:
            font_manager.findfont(name, fallback_to_default=False)
            cjk = name
            break
        except Exception:
            continue
    per_page = 26
    with PdfPages(path) as pdf:
        total_pages = max(1, (len(rows) + per_page - 1) // per_page)
        for page in range(total_pages):
            chunk = rows[page * per_page:(page + 1) * per_page]
            fig = plt.figure(figsize=(8.27, 11.69))
            ax = fig.add_subplot(111)
            ax.set_axis_off()
            title = "Q 简语速查表 第 %d/%d 页" % (page + 1, total_pages)
            if cjk:
                ax.set_title(title, fontproperties=font_manager.FontProperties(family=cjk))
            else:
                ax.set_title("Q-Code cheatsheet %d/%d" % (page + 1, total_pages))
            lines = []
            for item in chunk:
                lines.append("%-5s %s  |  %s" % (item["code"], item["zh"][:28], item["en"][:44]))
            for i, line in enumerate(lines):
                ax.text(0.02, 0.95 - i * 0.035, line, fontsize=8,
                        fontproperties=font_manager.FontProperties(family=cjk) if cjk else None,
                        transform=ax.transAxes, va="top")
            pdf.savefig(fig)
            plt.close(fig)
    return path


def total():
    return len(QCODES)
