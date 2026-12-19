"""只导出当前版本的行动提示。原帖、个人资格明细与会话标识不进入分享内容。"""

from datetime import UTC, datetime

from app.engine.intent import OCCASION
from app.engine.rules import SHANGHAI, rule
from app.providers.amap import PLACES
from app.schemas.cards import ActionCardBundle
from app.sessions.plan_store import PlanSession


def _escape(text: str) -> str:
    return (text.replace("\\", "\\\\").replace("\r\n", "\n").replace("\r", "\n")
            .replace("\n", "\\n").replace(";", "\\;").replace(",", "\\,"))


def _fold(line: str) -> str:
    """RFC 5545 §3.1 按 UTF-8 字节折行，续行前导空格也算一个字节。"""
    lines, current, size = [], "", 0
    for char in line:
        width = len(char.encode("utf-8"))
        if size + width > 75:
            lines.append(current)
            current, size = " ", 1
        current += char
        size += width
    return "\r\n".join([*lines, current])


def _calendar(plan: PlanSession, title: str, content: str) -> str:
    event = plan.context.event_at.astimezone(UTC)
    location = "南京软件谷云密城" if plan.context.city == "nanjing" else plan.context.city
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Fumian//Nanjing Visit 2.0//ZH",
        "CALSCALE:GREGORIAN", "BEGIN:VEVENT",
        f"UID:{plan.export_uid}@fumian.local", f"SEQUENCE:{plan.revision - 1}",
        f"DTSTAMP:{datetime.now(UTC):%Y%m%dT%H%M%SZ}", f"DTSTART:{event:%Y%m%dT%H%M%SZ}",
        "DURATION:PT1H", f"SUMMARY:{_escape(title)}", f"LOCATION:{_escape(location)}",
        "DESCRIPTION:" + _escape(content + "\n日历暂留一小时，实际时长请以邀请函为准。"),
        "END:VEVENT", "END:VCALENDAR",
    ]
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"


def export_card(plan: PlanSession, cards: ActionCardBundle) -> tuple[str, str]:
    ctx = plan.context
    event = ctx.event_at.astimezone(SHANGHAI)
    if ctx.city != "nanjing":
        title = f"赴面 · {ctx.city}｜{OCCASION[ctx.purpose]}"
        detail = cards.interview_day.travel[0].detail
        return f"**{title}**\n\n{event:%Y-%m-%d %H:%M}（北京时间）\n\n{detail}", _calendar(plan, title, detail)
    title = f"赴面 · 南京｜云密城{OCCASION[ctx.purpose]}"
    hub = PLACES.get(ctx.arrival_hub, "南京")
    day = cards.interview_day
    lines = [
        f"**{title}**",
        f"> {event:%Y-%m-%d} 周{'一二三四五六日'[event.weekday()]} {event:%H:%M}（北京时间）",
        f"**抵达**　{ctx.arrival_at:%m月%d日 %H:%M} · {hub}",
        "**出发前**　核对邀请函、楼栋与登记入口。",
    ]
    if cards.on_arrival.travel:
        lines.append("**换乘**　" + cards.on_arrival.travel[0].detail)
    boarding = f"{ctx.boarding_at:%H:%M} " if ctx.boarding_at else ""
    travel = day.travel[0]
    lines.append(f"**交通**　{boarding}{travel.title}。{travel.detail}")
    lines.append("**随身**　" + day.wear[0].detail)
    if ctx.needs_lodging:
        fit = cards.before_departure.stay[0].light
        stay = "本次不适用宁青驿站。" if fit == "red" else "先核实宁青驿站资格与床位。"
        lines.append(f"**住宿**　{stay}自订酒店先按自费安排，向邀请方确认报销。")
    cash = rule(plan.catalog, "CASH")
    if ctx.purpose == "interview" or any(card.code == "POLICY_STOPPED" for card in cards.before_departure.avoid):
        lines.append(f"**预算**　原 {cash.data.yuan} 元面试补贴已于 {cash.until} 停止。")
    if any(card.title == "留意站外引流" for card in cards.before_departure.avoid):
        lines.append("**避坑**　不要向帖子里的陌生人支付定金或提交证件。")
    return "\n\n".join(lines), _calendar(plan, title, "\n".join(lines[2:]).replace("**", ""))
