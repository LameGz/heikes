"""搜索结果先去噪，再按本次行程相关度排序。仅处理展示摘要，不改变原帖偏移。"""

import re
from html import unescape

from app.engine.companies import DIRECTORY, KNOWN
from app.privacy.redaction import mask_pii
from app.schemas.intent import Intent, WebSearchResult

BLOCKED = {
    "smzdm.com", "taobao.com", "tmall.com", "jd.com", "pinduoduo.com", "yangkeduo.com",
    "1688.com", "58.com", "anjuke.com", "fang.com", "lianjia.com", "ke.com", "fangdd.com",
    "ganji.com", "ziroom.com",
}
GUIDE_WORDS = ("南京", "软件谷", "云密城", "天隆寺", "宁双路", "雨花台", "宁青驿站", "接驳")
INTERVIEW = re.compile(r"面试|面经|技术面|一面|二面|终面|笔试|岗位")
NOISE = re.compile(r"购物攻略|什么值得买|领券|返利|写字楼(?:出租|租售)|招商热线|物业管理公司|"
                   r"周边信息\s*附近的酒店|租房求助|赏秋路线|超夯住宿|今日特价|招租|优惠券|话题\s*-\s*牛客网")
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27bf\ufe0f\ufffd]+")
TRIM = " \t\r\n|丨·•_—-，,、:：;；…~."
SIGNAL = re.compile(r"\d+\s*(?:分钟|min)|手撕|强化学习|控制算法|大模型|简历|项目|"
                    r"(?<![另第])[一二两三四1-4俩]\s*[位个名]?\s*面试官|SSP|技术面|一面|二面", re.I)


def blocked_domain(host: str) -> bool:
    host = host.casefold().rstrip(".")
    return any(host == domain or host.endswith("." + domain) for domain in BLOCKED)


def _interview_excerpt(text: str, limit: int) -> str:
    """取原文中完整的重点分句，保留原有顺序和否定语境。"""
    clauses = re.split(r"(?<=[。！？；])|\n+|\s+(?=面试官\d|追问：|\d+[.、])", text)
    selected = {}
    covered = set()
    for index, clause in sorted(enumerate(clauses), key=lambda p: -len(set(SIGNAL.findall(p[1])))):
        signals = set(SIGNAL.findall(clause))
        if signals - covered and len(clause) + sum(map(len, selected.values())) + len(selected) <= limit:
            selected[index] = clause.strip()
            covered.update(signals)
    return " ".join(selected[i] for i in sorted(selected)) or text


def clean_web_snippet(value: str, limit: int = 140, *, title: str = "") -> str:
    if not isinstance(value, str) or not value:
        return ""
    text = unescape(value)
    text = re.sub(r"[\u200b-\u200f\ufeff\u2060]", "", text)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*(?:\)|$)", r"\1", text)
    text = re.sub(r"<[^>]*>|https?://[^\s，。]+", " ", text)
    text = re.sub(r"(?i)MJ-NC-\d+-\d+(?:\s*-\s*)?|_牛客网|牛客科技©.*|·\s*面栈 MianStack$", "", text)
    text = re.sub(r"·\s*\d{4}-\d{2}-\d{2}\s*·?\s*$", "", text)
    text = re.sub(r"(?<!\*)\*{1,3}(?!\*)", "", text)
    text = re.sub(r"(?:电\s*话|手\s*机|联\s*系\s*方\s*式|微信|邮箱|QQ)\s*[:：]?\s*"
                  r"(?:[*＊]\s*){4,}|[*＊]{4,}", " ", mask_pii(text), flags=re.I)
    text = re.sub(r"[*＊#>\x60]|_{2,}|-{3,}|={3,}", "", text)
    text = re.sub(r"(?:作者|发布者)\s*[:：][ \t]*[^\s，,。；|]+[ \t-]*", "", text)
    text = re.sub(r"(类\s*型|车\s*位|电\s*梯\s*数|物\s*业\s*费|网\s*络)\s*[:：]\s*[^\s，,。；]+", "", text)
    text = re.sub(r"地\s+址\s*[:：]", "地址：", text)
    text = re.sub(r"^\s*(?:关注\s+|[0-9],\d{3}\s+)|[（(]\s*[）)]", "", text)
    text = re.sub(r"(?<=[。！？])\s*[\U0001F000-\U0001FAFF\ufe0f]+\s*[\u4e00-\u9fff]{1,3}$", "", text)
    text = EMOJI.sub(" ", text).strip()
    text = re.sub(r"\s+\d{1,2}[.、]?$", "", text)
    text = text.removeprefix(title).lstrip(TRIM)
    if len(text) > limit and SIGNAL.search(text):
        text = _interview_excerpt(text, limit)
    text = re.sub(r"(?m)^\s*\d{1,2}(?:[.、](?!\d)\s*|(?=介绍|选择|熟悉|对大模型))", "", text)
    text = " ".join(text.split())
    # 供应商常在最后一句中间截断，优先保留完整句或分句。
    clipped = len(text) > limit or text.endswith(("...", "…"))
    text = text.strip(TRIM)[:limit]
    if clipped:
        ends = [m.end() for m in re.finditer(r"[。！？；;!?]|(?<!\d)\.(?=\s)", text)]
        if not ends or ends[-1] < len(text) // 2:
            ends = [m.end() for m in re.finditer(r"[，,]", text)] or ends
        if ends:
            text = text[:ends[-1]]
        elif " " in text:
            text = text.rsplit(" ", 1)[0]
    text = re.sub(r"\s+([。！？；，、）)])", r"\1", text)
    return text.rstrip(TRIM)


def company_hit(text: str, target: str | None) -> bool:
    if not target:
        return False
    profile = DIRECTORY.get(target.casefold())
    return any(name.casefold() in text.casefold() for name in (profile.aliases if profile else [target]))


def relevance(item: WebSearchResult, intent: Intent) -> int:
    text = f"{item.title} {item.snippet}"
    if NOISE.search(text):
        return 0
    if item.category == "community_guide":
        hits = sum(word in text for word in GUIDE_WORDS)
        if not hits:
            return 0
        return hits + sum(word in text for word in ("地铁", "接驳", "住宿", "吃饭", "签到", "考场"))
    company = company_hit(text, intent.target_company)
    if not company and (intent.target_company or "").casefold() in DIRECTORY and KNOWN.search(item.title):
        return 0
    role = bool(intent.target_role and intent.target_role.casefold() in text.casefold())
    if not item.snippet and not (INTERVIEW.search(text) or role):
        return 0
    if not (company or role or INTERVIEW.search(text)):
        return 0
    detail = sum(word in text for word in ("面试官", "项目", "手撕", "分钟", "min", "强化学习", "SSP"))
    return 1 + 5 * company + 3 * role + 2 * bool(INTERVIEW.search(text)) + detail


def guide_checklist(web: list[WebSearchResult], intent: Intent) -> list[str]:
    """攻略只触发核对动作，出口编号、价格、资格仍由活动通知和规则层决定。"""
    tips = []
    for item in web:
        if item.category != "community_guide":
            continue
        text = f"{item.title} {item.snippet}"
        if "天隆寺" in text and re.search(r"接驳|地铁|出入口|换乘", text):
            tips.append("在天隆寺换乘前，对照当日站牌确认上车点")
        if intent.needs_lodging and re.search(r"住宿|驿站|酒店", text):
            tips.append("订房前核对退改期限和到园区的实际步行距离")
        if intent.asks_food and re.search(r"食堂|吃饭|午餐|简餐", text):
            tips.append("去园区食堂前确认访客能否用餐和供餐时间")
    return list(dict.fromkeys(tips))
