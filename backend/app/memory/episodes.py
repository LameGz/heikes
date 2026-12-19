"""按上海时区的活动月份复盘。仅保存结构化字段和脱敏的短经验。"""

import re
import secrets
import sqlite3
from collections import Counter
from contextlib import closing, contextmanager
from datetime import UTC, date, datetime
from itertools import groupby

from app.db import connect, initialize_episodes
from app.engine.companies import DIRECTORY
from app.engine.intent import OCCASION
from app.engine.rules import SHANGHAI
from app.memory import preferences
from app.schemas.companion import EpisodeInput, EpisodeReceipt, MonthlyRecap, RecalledMemory, TimelineSummary

PREPARATION = {
    "interview": "挑一个项目整理难点和结果，安排一次模拟面试。",
    "exam": "做一次限时模拟，提前确认准考证打印时间和考点入口。",
    "conference": "先圈出两场重点议程，核对签到地点并准备交流问题。",
    "hackathon": "同队友排一次完整演示，准备离线备份和设备清单。",
}


@contextmanager
def _connection(db: preferences.Database):
    if isinstance(db, sqlite3.Connection):
        yield db
    else:
        # companion 也可独立挂载，此时主应用没有运行迁移。
        with closing(connect(db)) as conn:
            initialize_episodes(conn)
            yield conn


def _label(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip()
    if (preferences.redact_text(value) != value or re.search(r"电话|微信|联系|邮箱|加微|手机|账号|\d{5}", value)
            or not re.fullmatch(r"[\w .+#·&()（）/-]{1,48}", value)):
        return None
    return value


def _lesson(value: str | None, purpose: str) -> str:
    text = " ".join((value or "").split())
    # 对整条输入检查后再截断，避免截断后无法识别联系方式。可疑输入只存固定建议。
    compact = re.sub(r"[\s.\-_\u200b-\u200f\ufeff]", "", text)
    if (not preferences.safe_memory_fields(text)
            or re.search(r"\d{5}|@|联系|邮箱|账号|住址|身份证|护照|学号|房间号|https?[:：]|[＊*]", compact, re.I)):
        return PREPARATION[purpose]
    if len(text) > 140:
        end = max(text.rfind(mark, 0, 140) for mark in "。！？；")
        text = text[:end + 1 if end >= 0 else 140]
    return text


def record_episode(owner: str, entry: EpisodeInput, *, db: preferences.Database) -> EpisodeReceipt:
    fields = entry.model_dump()
    for key in ("target_company", "target_role", "arrival_hub"):
        fields[key] = _label(fields[key])
    city = _label(entry.city)
    fields["city"] = city if city and re.fullmatch(r"[a-zA-Z\u4e00-\u9fff ·]{2,24}", city) else "南京"
    fields["reusable_lesson"] = _lesson(entry.reusable_lesson, entry.purpose)
    note = " · ".join(filter(None, (OCCASION[entry.purpose], fields["target_company"], fields["target_role"])))
    receipt = EpisodeReceipt(**fields, episode_id=secrets.token_hex(16),
                             month_key=entry.event_date.isoformat()[:7], summary_note=note,
                             created_at=datetime.now(UTC))
    with _connection(db) as conn, conn:
        conn.execute("""
            INSERT INTO visit_episode
              (episode_id, owner_session, month_key, event_date, purpose, target_company, target_role,
               arrival_hub, estimated_budget, summary_note, created_at, city, reusable_lesson)
            VALUES (:episode_id, :owner_session, :month_key, :event_date, :purpose, :target_company,
                    :target_role, :arrival_hub, :estimated_budget, :summary_note, :created_at, :city, :reusable_lesson)
        """, {**receipt.model_dump(mode="json"), "owner_session": owner})
    return receipt


def _company_key(name: str | None) -> str:
    key = (name or "").strip().casefold()
    return DIRECTORY[key].aliases[0] if key in DIRECTORY else key


def _role_key(role: str | None) -> str:
    return re.sub(r"(?:工程师|岗位|岗)+$", "", (role or "").strip().casefold())


def recall_similar_episodes(owner: str, *, event_date: date, purpose: str,
                            target_company: str | None = None, target_role: str | None = None,
                            city: str = "南京", db: preferences.Database) -> list[RecalledMemory]:
    """只读本会话，按相似性、活动日期、录入先后取三条，重排同一行程不挤占名额。"""
    company, role = _company_key(target_company), _role_key(target_role)
    when = event_date.isoformat()
    with _connection(db) as conn:
        rows = conn.execute("""
            SELECT episode_id, month_key, city, event_date, purpose, target_company, target_role, reusable_lesson
            FROM visit_episode WHERE owner_session=? AND event_date<=?
            ORDER BY event_date DESC, rowid DESC
        """, (owner, when)).fetchall()
    ranked, seen = [], set()
    for row in rows:
        previous, job = _company_key(row["target_company"]), _role_key(row["target_role"])
        if row["event_date"] == when and previous == company:
            continue
        location = row["city"].removesuffix("市")
        key = (row["event_date"], location, previous, job, row["purpose"])
        if key in seen:
            continue
        seen.add(key)
        same_purpose = row["purpose"] == purpose
        same_city = location == city.removesuffix("市")
        matches = [(5, "同公司", company and company == previous), (4, "同岗位", role and role == job),
                   (3, "同活动类型", same_purpose), (2, "同城市", same_city),
                   (1, "跨城市同类经验", not same_city and same_purpose)]
        score = sum(points for points, _, hit in matches if hit)
        if score:
            reason = "、".join(label for _, label, hit in matches if hit)
            ranked.append((score, reason, row))
    ranked.sort(key=lambda item: -item[0])
    result = []
    for _, reason, row in ranked[:3]:
        data = dict(row)
        data["reusable_lesson"] = _lesson(row["reusable_lesson"], row["purpose"])
        result.append(RecalledMemory(**data, match_reason=reason))
    return result


def _rank(rows: list[sqlite3.Row], field: str) -> list[str]:
    return [name for name, _ in Counter(r[field] for r in rows if r[field]).most_common()]


def _recap(month: str, rows: list[sqlite3.Row]) -> MonthlyRecap:
    companies = _rank(rows, "target_company")
    roles = _rank(rows, "target_role")
    purposes = _rank(rows, "purpose")
    budget = sum(row["estimated_budget"] for row in rows)
    focus = "、".join([*companies[:2], *roles[:2]])
    text = f"计划 {len(rows)} 次{'、'.join(OCCASION[p] for p in purposes)}"
    if focus:
        text += f"，涉及{focus}"
    return MonthlyRecap(month=month, visit_count=len(rows), companies=companies, roles=roles,
                        purposes=purposes, total_budget=budget, highlight=f"{text}，预算合计 {budget} 元。")


def timeline_summary(owner: str, months: int, *, db: preferences.Database) -> TimelineSummary:
    today = datetime.now(SHANGHAI).date()
    year, month = divmod(today.year * 12 + today.month - min(12, max(1, months)), 12)
    start = f"{year:04d}-{month + 1:02d}"
    end = today.isoformat()[:7]
    with _connection(db) as conn:
        rows = conn.execute("""
            SELECT month_key, purpose, target_company, target_role, estimated_budget
            FROM visit_episode WHERE owner_session=? AND month_key BETWEEN ? AND ?
            ORDER BY month_key DESC, event_date DESC, rowid DESC
        """, (owner, start, end)).fetchall()
        prefs = [item.content for item in preferences.recall_top_k(owner, db=conn)]
    recaps = [_recap(key, list(group)) for key, group in groupby(rows, lambda r: r["month_key"])]
    summary = "所选月份还没有行程记录，规划行程或补录后即可复盘。"
    preparation = "下月先列出目标公司或活动，逐一核对报名截止日和到场时间。"
    spending = "订票前列出往返、食宿和应急预算，未确认的补贴先不抵扣。"
    if rows:
        total = sum(item.total_budget for item in recaps)
        summary = f"{start} 至 {end}，有 {len(recaps)} 个月记录了行程，共 {len(rows)} 次，预计合计 {total} 元。"
        for key, label in (("target_company", "主要单位"), ("target_role", "关注方向")):
            if names := _rank(rows, key):
                summary += f"{label}有{'、'.join(names[:3])}。"
        if len(recaps) >= 2:
            first, last = recaps[-1], recaps[0]
            summary += f"月预算从 {first.month} 的 {first.total_budget} 元到 {last.month} 的 {last.total_budget} 元。"
        latest = recaps[0]
        focus = "、".join(latest.companies[:1] + latest.roles[:1])
        action = PREPARATION[latest.purposes[0]]
        preparation = (f"围绕{focus}，" if focus else "") + action
        if total:
            spending = f"以每次约 {round(total / len(rows))} 元的历史预算为参考，按下月票价和住宿晚数重新核价。"
    if prefs:
        summary += f"当前偏好以{'、'.join(prefs[:3])}为主。"
    route = (f"按“{prefs[0]}”筛选下月方案，出发前一天复核交通和住宿。" if prefs else
             "出发前一天复核天气和接驳班次，另存一条常规公交路线。")
    return TimelineSummary(total_visits=len(rows), months_covered=len(recaps), monthly_recaps=recaps,
                           top_preferences=prefs, overall_summary=summary,
                           next_month_advice=[preparation, spending, route])
