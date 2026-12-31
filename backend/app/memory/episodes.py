"""按上海时区的活动月份复盘。仅保存结构化字段和脱敏的短经验。"""

import re
import secrets
import sqlite3
from collections import Counter
from contextlib import closing, contextmanager, nullcontext
from datetime import UTC, date, datetime
from itertools import groupby
from typing import Literal

from pydantic import BaseModel, Field

from app.cities import CITY
from app.db import connect, initialize_episodes
from app.engine.advertising import scan_lead
from app.engine.companies import DIRECTORY
from app.engine.intent import OCCASION
from app.engine.rules import SHANGHAI
from app.memory import preferences
from app.schemas.companion import EpisodeInput, EpisodeReceipt, MonthlyRecap, RecalledMemory, TimelineSummary
from app.schemas.intent import Citation


class EpisodeKnowledge(BaseModel):
    prep_methods: list[str] = Field(default_factory=list)
    top_sources: list[Citation] = Field(default_factory=list)
    food_tip: str = ""
    lodging_tip: str = ""
    user_feedback: str | None = None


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


def _safe_note(value: str | None) -> str | None:
    text = " ".join((value or "").split())
    # 对整条输入检查后再截断，避免截断后无法识别联系方式。可疑输入只存固定建议。
    compact = re.sub(r"[\s.\-_\u200b-\u200f\ufeff]", "", text)
    if (not preferences.safe_memory_fields(text) or scan_lead(text) != "none"
            or re.search(r"\d{5}|@|联系(?:人|方式|我)|邮箱|账号|住址|身份证|护照|学号|房间号|https?[:：]|[＊*]", compact, re.I)):
        return None
    return text


def _lesson(value: str | None, purpose: str) -> str:
    text = _safe_note(value) or PREPARATION[purpose]
    if len(text) > 140:
        end = max(text.rfind(mark, 0, 140) for mark in "。！？；")
        text = text[:end + 1 if end >= 0 else 140]
    return text


def record_episode(owner: str, entry: EpisodeInput, *, db: preferences.Database,
                   episode_id: str | None = None, episode_status: Literal["draft", "planned"] = "planned",
                   knowledge: EpisodeKnowledge | None = None) -> EpisodeReceipt:
    fields = entry.model_dump()
    for key in ("target_company", "target_role", "arrival_hub"):
        fields[key] = _label(fields[key])
    if CITY.fullmatch(fields["target_company"] or ""):
        fields["target_company"] = None
    city = _label(entry.city)
    fields["city"] = city if city and re.fullmatch(r"[a-zA-Z\u4e00-\u9fff ·]{2,24}", city) else "南京"
    fields["reusable_lesson"] = _lesson(entry.reusable_lesson, entry.purpose)
    note = " · ".join(filter(None, (OCCASION[entry.purpose], fields["target_company"], fields["target_role"])))
    receipt = EpisodeReceipt(**fields, episode_id=episode_id or secrets.token_hex(16),
                             month_key=entry.event_date.isoformat()[:7], summary_note=note, created_at=datetime.now(UTC))
    params = {**receipt.model_dump(mode="json"), "owner_session": owner, "episode_status": episode_status,
              "knowledge_json": (knowledge or EpisodeKnowledge()).model_dump_json()}
    with _connection(db) as conn, conn:
        if episode_id:
            # 重新规划不能冲掉亲历反馈。归属检查和写入在同一条语句中完成。
            updated = conn.execute("""
                UPDATE visit_episode SET month_key=:month_key, event_date=:event_date, purpose=:purpose,
                    target_company=:target_company, target_role=:target_role, arrival_hub=:arrival_hub,
                    estimated_budget=:estimated_budget, summary_note=:summary_note, city=:city,
                    episode_status=CASE WHEN episode_status='completed_feedback' THEN episode_status ELSE :episode_status END,
                    reusable_lesson=CASE WHEN episode_status='completed_feedback' THEN reusable_lesson ELSE :reusable_lesson END,
                    knowledge_json=json_set(:knowledge_json, '$.user_feedback', json_extract(knowledge_json, '$.user_feedback'))
                WHERE owner_session=:owner_session AND episode_id=:episode_id
                RETURNING created_at, reusable_lesson
            """, params).fetchone()
            if updated:
                return EpisodeReceipt.model_validate({**receipt.model_dump(), **dict(updated)})
            # 不接受客户端指定的新主键，也不透露该编号是否属于他人。
            params["episode_id"] = receipt.episode_id = secrets.token_hex(16)
        conn.execute("""
            INSERT INTO visit_episode
              (episode_id, owner_session, month_key, event_date, purpose, target_company, target_role,
               arrival_hub, estimated_budget, summary_note, created_at, city, reusable_lesson,
               episode_status, knowledge_json)
            VALUES (:episode_id, :owner_session, :month_key, :event_date, :purpose, :target_company,
                    :target_role, :arrival_hub, :estimated_budget, :summary_note, :created_at, :city, :reusable_lesson,
                    :episode_status, :knowledge_json)
        """, params)
    return receipt


def attach_feedback_to_episode(owner_session: str, episode_id: str | None, target_type: str, vote: str,
                               safe_comment: str, *, db: preferences.Database) -> bool:
    comment = _safe_note(safe_comment)
    if not comment or not re.search(r"[\u4e00-\u9fffA-Za-z]", comment):
        return False
    topic = {"shuttle": "接驳", "food": "用餐", "lodging": "住宿", "post": "现场"}[target_type]
    label = "踩坑" if vote == "outdated_or_pitfall" else "心得"
    with _connection(db) as conn, (nullcontext() if conn.in_transaction else conn):
        return bool(conn.execute("""
            UPDATE visit_episode SET episode_status='completed_feedback', reusable_lesson=?,
                knowledge_json=json_set(json_patch(?, knowledge_json), '$.user_feedback', ?)
            WHERE owner_session=? AND episode_id=COALESCE(?, (
                SELECT episode_id FROM visit_episode WHERE owner_session=? ORDER BY rowid DESC LIMIT 1
            ))
        """, (f"{topic}{label}：{comment}"[:140], EpisodeKnowledge().model_dump_json(), comment,
              owner_session, episode_id, owner_session)).rowcount)


def routing_history(owner: str, *, episode_id: str | None, db: preferences.Database) -> tuple[dict | None, list[dict]]:
    """当前行程仅用于续填。历史选项不读原帖、反馈和草稿。"""
    with _connection(db) as conn:
        current = conn.execute("""
            SELECT city, event_date, purpose, target_company, target_role, arrival_hub
            FROM visit_episode WHERE owner_session=? AND episode_id=?
        """, (owner, episode_id)).fetchone() if episode_id else None
        history = conn.execute("""
            SELECT month_key, event_date, target_company, target_role, episode_status FROM visit_episode
            WHERE owner_session=? AND episode_id IS NOT ? AND purpose='interview'
              AND episode_status!='draft' AND (target_company IS NOT NULL OR target_role IS NOT NULL)
            ORDER BY event_date DESC, rowid DESC LIMIT 12
        """, (owner, episode_id)).fetchall()
    active = dict(current) if current else None
    choices = [dict(row) for row in history]
    for item in [active, *choices]:
        if item and CITY.fullmatch(item["target_company"] or ""):
            item["target_company"] = None
    return active, choices


def _company_key(name: str | None) -> str:
    key = (name or "").strip().casefold()
    return DIRECTORY[key].aliases[0] if key in DIRECTORY else key


def _role_key(role: str | None) -> str:
    return re.sub(r"(?:工程师|岗位|岗)+$", "", (role or "").strip().casefold())


def _adjustment(lesson: str, previous_purpose: str, purpose: str, experienced: bool, method: str | None) -> str:
    """只按已知主题选动作，不把未经核实的反馈当作本次事实。"""
    if previous_purpose == "hackathon" and purpose == "interview":
        return "把参赛项目整理成面试案例，并备好离线演示"
    travel = [
        ("接驳|换乘|班车|堵车|地铁", "提前核对换乘时段，留一条不依赖接驳的路线"),
        ("住宿|酒店", "先核对住宿取消期限，再按本次报价留预算"),
        ("用餐|食堂|吃饭", "先确认供餐时间和访客限制，备选一家附近的简餐店"),
        ("门禁|入口|登记|迟到|排队", "先向邀请方确认访客入口，给排队登记多留时间"),
    ]
    practice = []
    if previous_purpose == purpose == "interview":
        practice = [
            ("手撕|写代码", "复用手撕练习，限时写完再验边界用例"),
            ("强化学习", "复盘强化学习项目的奖励设计和对照实验"),
            ("控制算法", "重练控制算法选型，带上误差对比"),
            ("项目", "复用项目复盘提纲，补上个人贡献和量化结果"),
            ("自我介绍", "重练一分钟自我介绍，突出匹配岗位的成果"),
            ("算法|复杂度", "加练一道算法题，讲清复杂度和边界用例"),
        ]
    if experienced:
        for pattern, action in travel:
            if re.search(pattern, lesson):
                return action
    for pattern, action in practice:
        if re.search(pattern, lesson):
            return action
    if practice and method:
        return f"沿用上次的练习方法，{method}"
    for pattern, action in travel:
        if re.search(pattern, lesson):
            return action
    if "预算" in lesson:
        return "复用费用清单，按这次的票价和食宿重新估算"
    return PREPARATION[purpose].rstrip("。")


def recall_similar_episodes(owner: str, *, event_date: date, purpose: str,
                            target_company: str | None = None, target_role: str | None = None,
                            city: str = "南京", exclude_episode_id: str | None = None,
                            db: preferences.Database) -> list[RecalledMemory]:
    """只读本会话，按相似性、活动日期、录入先后取三条，重排同一行程不挤占名额。"""
    company, role = _company_key(target_company), _role_key(target_role)
    when = event_date.isoformat()
    with _connection(db) as conn:
        rows = conn.execute("""
            SELECT episode_id, month_key, city, event_date, purpose, target_company, target_role, reusable_lesson,
                   episode_status, json_extract(knowledge_json, '$.prep_methods[0]') AS prep_method
            FROM visit_episode WHERE owner_session=? AND event_date<=?
              AND episode_status!='draft' AND episode_id IS NOT ?
            ORDER BY event_date DESC, rowid DESC
        """, (owner, when, exclude_episode_id)).fetchall()
    ranked, seen = [], set()
    for row in rows:
        previous, job = _company_key(row["target_company"]), _role_key(row["target_role"])
        experienced = row["episode_status"] == "completed_feedback"
        if not experienced and row["event_date"] == when and previous == company:
            continue
        location = row["city"].removesuffix("市")
        key = (row["event_date"], location, previous, job, row["purpose"])
        same_purpose = row["purpose"] == purpose
        same_city = location == city.removesuffix("市")
        matches = [(5, "同公司", company and company == previous), (4, "同岗位", role and role == job),
                   (3, "同活动类型", same_purpose), (2, "同城市", same_city),
                   (1, "跨城市同类经验", not same_city and same_purpose)]
        score = sum(points for points, _, hit in matches if hit)
        if score:
            reason = "、".join(label for _, label, hit in matches if hit)
            if experienced:
                score += 3
                reason += "、亲历反馈"
            ranked.append((score, reason, row, key))
    ranked.sort(key=lambda item: -item[0])
    result = []
    for _, reason, row, key in ranked:
        if key in seen:
            continue
        seen.add(key)
        data = dict(row)
        method = data.pop("prep_method")
        data["reusable_lesson"] = _lesson(row["reusable_lesson"], row["purpose"])
        action = _adjustment(data["reusable_lesson"], row["purpose"], purpose,
                             row["episode_status"] == "completed_feedback", method)
        result.append(RecalledMemory(**data, match_reason=reason, applied_adjustment=action))
        if len(result) == 3:
            break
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


def timeline_summary(
    owner: str,
    months: int,
    *,
    db: preferences.Database,
    preferences_override: list[str] | None = None,
) -> TimelineSummary:
    today = datetime.now(SHANGHAI).date()
    year, month = divmod(today.year * 12 + today.month - min(12, max(1, months)), 12)
    start = f"{year:04d}-{month + 1:02d}"
    end = today.isoformat()[:7]
    with _connection(db) as conn:
        rows = conn.execute("""
            SELECT month_key, purpose, target_company, target_role, estimated_budget
            FROM visit_episode WHERE owner_session=? AND month_key BETWEEN ? AND ? AND episode_status!='draft'
            ORDER BY month_key DESC, event_date DESC, rowid DESC
        """, (owner, start, end)).fetchall()
        prefs = (
            list(preferences_override)
            if preferences_override is not None
            else [item.content for item in preferences.recall_top_k(owner, db=conn, persist_decay=False)]
        )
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
