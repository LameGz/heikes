"""MVP v5 SQLite 持久化仓储：决策会话、场点结构化实况（6态）、群聊求证卡与审核撤销。"""

import json
import secrets
import sqlite3
from collections import Counter
from datetime import UTC, datetime, timedelta

from app.errors import ServiceError
from app.schemas.router import (
    FieldObservationInput, FieldObservationReceipt, FieldPulseSummary,
    ModerationResult, ObservationStatus, ObservationType,
    ShareCardCreateInput, ShareCardPublicView, ShareQuestionType,
)

# 按观察类型划分的初始有效期（分钟），避免一刀切 48 小时
FRESHNESS_MINUTES: dict[ObservationType, int] = {
    "queue": 60,
    "shuttle_wait": 90,
    "gate_access": 48 * 60,
    "visitor_reg": 48 * 60,
    "canteen": 7 * 24 * 60,
    "lodging_exp": 30 * 24 * 60,
}

# 去重时间桶（分钟）：同一会话对同一对象在同一时间窗内只计 1 票
DEDUPE_BUCKET_MINUTES: dict[ObservationType, int] = {
    "queue": 30,
    "shuttle_wait": 45,
    "gate_access": 12 * 60,
    "visitor_reg": 12 * 60,
    "canteen": 24 * 60,
    "lodging_exp": 7 * 24 * 60,
}

ALLOWED_VALUES: dict[ObservationType, dict[str, str]] = {
    "gate_access": {
        "walk_in": "可直接进入",
        "reservation_required": "需要提前预约 / 访客码",
        "closed": "入口临时关闭 / 不可进",
        "unknown": "暂不清楚",
    },
    "shuttle_wait": {
        "boarded_on_time": "准点坐到接驳车",
        "boarded_after_wait": "排队后坐到接驳车",
        "missed_or_no_bus": "等候后未等到车（改乘其他交通）",
        "unknown": "暂不清楚",
    },
    "queue": {
        "no_queue": "基本免排队",
        "short_wait": "轻度排队（约5–15分钟）",
        "long_wait": "明显排队（15分钟以上）",
        "unknown": "暂不清楚",
    },
    "visitor_reg": {
        "qr_on_site": "现场扫码即可登记",
        "hr_invite_required": "需邀请方提前报备 / 访客码",
        "id_card_only": "刷身份证即可",
        "unknown": "暂不清楚",
    },
    "canteen": {
        "visitor_allowed": "访客可直接用餐",
        "internal_only": "仅内部员工可用",
        "closed": "该时段未营业",
        "unknown": "暂不清楚",
    },
    "lodging_exp": {
        "recommended": "实际体验符合预期",
        "pitfall": "实际体验踩坑 / 与网帖不符",
        "unknown": "暂不清楚",
    },
}

SPOT_LABELS = {
    "east_gate": "东门",
    "west_gate": "西门",
    "south_gate": "南门",
    "north_gate": "北门",
    "tianlongsi_exit3": "天隆寺3号口接驳点",
    "canteen": "园区食堂",
}
VENUE_LABELS = {
    "yunmicheng": "南京软件谷 · 云密城",
    "nanjing_south": "南京南站",
    "tianlongsi": "天隆寺地铁站",
}
TIME_WINDOW_LABELS = {
    "now": "现在",
    "today_morning": "今天上午",
    "today_afternoon": "今天下午",
    "today_evening": "今天傍晚",
    "today": "今天",
}

SHARE_QUESTION_TEMPLATES: dict[ShareQuestionType, str] = {
    "gate_access": "你{window}从{venue}{spot}进入了吗？目前通行情况如何？",
    "shuttle_wait": "你{window}在{venue}{spot}坐到免费接驳车了吗？",
    "queue": "{window}{venue}{spot}现场排队情况如何？",
    "visitor_reg": "{window}{venue}{spot}访客登记需要提前报备吗？",
    "canteen": "{window}{venue}{spot}访客可以直接用餐吗？",
}


def _now() -> datetime:
    return datetime.now(UTC)


def _bucket(ts: datetime, obs_type: ObservationType) -> str:
    minutes = DEDUPE_BUCKET_MINUTES[obs_type]
    epoch_bucket = int(ts.timestamp()) // (minutes * 60)
    return f"{obs_type}:{epoch_bucket}"


def save_decision(
    db: sqlite3.Connection,
    *,
    decision_id: str,
    owner_session: str,
    primary_route: str,
    ruleset_version: str,
    city: str,
    venue_id: str | None,
    saved: bool,
    context_payload: dict,
    decision_payload: dict,
) -> tuple[int, int]:
    """持久化决策记录并维护 input_revision / result_revision，重启后 100% 可恢复。"""
    now_iso = _now().isoformat()
    with db:
        existing = db.execute(
            """SELECT input_revision, result_revision FROM decision_session
               WHERE decision_id=? AND owner_session=?""",
            (decision_id, owner_session),
        ).fetchone()
        if existing:
            inp_rev = existing["input_revision"] + 1
            res_rev = existing["result_revision"] + 1
            db.execute(
                """UPDATE decision_session
                   SET primary_route=?, input_revision=?, result_revision=?, ruleset_version=?,
                       city=?, venue_id=?, saved=CASE WHEN ?=1 THEN 1 ELSE saved END,
                       context_json=?, decision_json=?, updated_at=?
                   WHERE decision_id=? AND owner_session=?""",
                (
                    primary_route, inp_rev, res_rev, ruleset_version, city, venue_id,
                    int(saved), json.dumps(context_payload, ensure_ascii=False),
                    json.dumps(decision_payload, ensure_ascii=False), now_iso,
                    decision_id, owner_session,
                ),
            )
            return inp_rev, res_rev
        db.execute(
            """INSERT INTO decision_session
               (decision_id, owner_session, primary_route, input_revision, result_revision,
                ruleset_version, city, venue_id, saved, context_json, decision_json, created_at, updated_at)
               VALUES (?, ?, ?, 1, 1, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                decision_id, owner_session, primary_route, ruleset_version, city, venue_id,
                int(saved), json.dumps(context_payload, ensure_ascii=False),
                json.dumps(decision_payload, ensure_ascii=False), now_iso, now_iso,
            ),
        )
        return 1, 1


def get_decision(db: sqlite3.Connection, *, decision_id: str, owner_session: str) -> dict | None:
    row = db.execute(
        """SELECT decision_id, primary_route, input_revision, result_revision, ruleset_version,
                  city, venue_id, saved, context_json, decision_json, created_at, updated_at
           FROM decision_session WHERE decision_id=? AND owner_session=?""",
        (decision_id, owner_session),
    ).fetchone()
    if not row:
        return None
    data = dict(row)
    data["context"] = json.loads(data.pop("context_json"))
    data["decision"] = json.loads(data.pop("decision_json"))
    return data


def _ttl_minutes(obs_type: ObservationType, obs_value: str) -> int:
    # 临时入口关闭按文档约定 4 小时失效，其余按观察类型配置
    if obs_type == "gate_access" and obs_value == "closed":
        return 4 * 60
    return FRESHNESS_MINUTES[obs_type]


def record_observation(
    db: sqlite3.Connection,
    *,
    owner_session: str,
    body: FieldObservationInput,
    source_kind: str = "direct",
    share_id: str | None = None,
) -> FieldObservationReceipt:
    """记录结构化场点实测：校验枚举值、拒绝未来时间伪造、按对象+时间桶去重。"""
    allowed = ALLOWED_VALUES.get(body.obs_type, {})
    if body.obs_value not in allowed:
        raise ServiceError("INVALID_OBSERVATION", "obs_value")

    now = _now()
    observed = (body.observed_at.astimezone(UTC) if body.observed_at else now)
    if observed > now + timedelta(seconds=10):
        raise ServiceError("INVALID_OBSERVATION", "observed_at")

    ttl_min = _ttl_minutes(body.obs_type, body.obs_value)
    expires = observed + timedelta(minutes=ttl_min)
    bucket = _bucket(observed, body.obs_type)
    obs_id = secrets.token_hex(16)
    is_authoritative = source_kind in ("official", "editorial")
    status: ObservationStatus = "confirmed" if is_authoritative else "reported"
    confirmed_at = now.isoformat() if is_authoritative else None

    deduplicated = False
    with db:
        existing = db.execute(
            """SELECT observation_id, obs_value, status, confirmed_at, expires_at FROM field_observation
               WHERE owner_session=? AND venue_id=? AND spot_id=? AND obs_type=?
                 AND window_bucket=? AND status != 'revoked'""",
            (owner_session, body.venue_id, body.spot_id, body.obs_type, bucket),
        ).fetchone()
        if existing:
            obs_id = existing["observation_id"]
            deduplicated = True
            # 结构性保护：已被管理员/官方确认的记录，普通用户严禁以重投篡改其 observed_at、expires_at 或 status！
            if existing["status"] == "confirmed" and not is_authoritative:
                expires = datetime.fromisoformat(existing["expires_at"])
            else:
                keep_confirmed = existing["status"] == "confirmed" and existing["obs_value"] == body.obs_value
                next_status = "confirmed" if keep_confirmed else status
                next_confirmed_at = existing["confirmed_at"] if keep_confirmed else confirmed_at
                db.execute(
                    """UPDATE field_observation
                       SET obs_value=?, wait_bucket=?, visitor_type=?, observed_at=?, expires_at=?,
                           status=?, confirmed_at=?
                       WHERE observation_id=?""",
                    (body.obs_value, body.wait_bucket, body.visitor_type, observed.isoformat(),
                     expires.isoformat(), next_status, next_confirmed_at, obs_id),
                )
        else:
            db.execute(
                """INSERT INTO field_observation
                   (observation_id, owner_session, venue_id, spot_id, obs_type, obs_value, wait_bucket,
                    visitor_type, source_kind, share_id, window_bucket, status, observed_at, expires_at, confirmed_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    obs_id, owner_session, body.venue_id, body.spot_id, body.obs_type, body.obs_value,
                    body.wait_bucket, body.visitor_type, source_kind, share_id, bucket, status,
                    observed.isoformat(), expires.isoformat(), confirmed_at,
                ),
            )

    pulse = aggregate_pulse(db, venue_id=body.venue_id, spot_id=body.spot_id, obs_type=body.obs_type)
    return FieldObservationReceipt(
        observation_id=obs_id,
        deduplicated=deduplicated,
        status=pulse.status if not deduplicated else status,
        expires_at=expires.isoformat(),
        pulse=pulse,
    )


def aggregate_pulse(
    db: sqlite3.Connection,
    *,
    venue_id: str,
    spot_id: str,
    obs_type: ObservationType,
    now: datetime | None = None,
) -> FieldPulseSummary:
    """按 6 态观察机聚合近期结构化实况：排除撤销与过期、关联来源去膨胀、显式呈现分歧。"""
    current = now or _now()
    now_iso = current.isoformat()
    ttl_min = FRESHNESS_MINUTES[obs_type]
    rows = db.execute(
        """SELECT observation_id, owner_session, obs_value, visitor_type, source_kind, share_id,
                  status, observed_at, expires_at, confirmed_at
           FROM field_observation
           WHERE venue_id=? AND spot_id=? AND obs_type=? AND status != 'revoked'
           ORDER BY observed_at DESC""",
        (venue_id, spot_id, obs_type),
    ).fetchall()

    active = [
        dict(r) for r in rows
        if r["expires_at"] > now_iso and r["observed_at"] <= now_iso and r["obs_value"] != "unknown"
    ]
    expired = [dict(r) for r in rows if r["expires_at"] <= now_iso]

    if not active:
        status: ObservationStatus = "stale" if expired else "reported"
        summary = (
            f"近期（{ttl_min}分钟窗内）暂无有效现场实测，历史观察已过时效，建议保留备选或发起群聊求证。"
            if expired
            else "暂无近期现场实测，建议按邀请函准备或生成求证卡问问同场伙伴。"
        )
        return FieldPulseSummary(
            venue_id=venue_id,
            spot_id=spot_id,
            obs_type=obs_type,
            status=status,
            total_valid=0,
            independent_sources=0,
            leading_value=None,
            leading_count=0,
            dissent_count=0,
            breakdown={},
            latest_observed_at=expired[0]["observed_at"] if expired else None,
            freshness_window_minutes=ttl_min,
            summary_text=summary,
        )

    counts = Counter(r["obs_value"] for r in active)
    # 独立来源计数：同一 share_id 下集中匿名回答视为同一关联组，避免刷票伪造多源印证
    indep_keys_by_val: dict[str, set[str]] = {}
    all_indep: set[str] = set()
    confirmed_rows: list[dict] = []
    for r in active:
        if r["status"] == "confirmed" or r["source_kind"] in ("official", "editorial"):
            confirmed_rows.append(r)
        src_key = f"share:{r['share_id']}" if r["source_kind"] == "share_card" and r["share_id"] else f"user:{r['owner_session']}"
        indep_keys_by_val.setdefault(r["obs_value"], set()).add(src_key)
        all_indep.add(src_key)

    labels = ALLOWED_VALUES.get(obs_type, {})
    ordered = counts.most_common()

    if confirmed_rows:
        # 严格按审核确认时间 confirmed_at 降序选最新权威结论（旧库无 confirmed_at 时回退 observed_at）
        confirmed_rows.sort(
            key=lambda r: (r.get("confirmed_at") or r.get("observed_at") or ""),
            reverse=True,
        )
        leading_value = confirmed_rows[0]["obs_value"]
        leading_count = counts[leading_value]
        dissent_count = sum(c for v, c in counts.items() if v != leading_value)
        leading_label = labels.get(leading_value, leading_value)
        status = "confirmed"
        extra = f"（另有 {dissent_count} 条近期普通反馈不同，建议现场复核）" if dissent_count > 0 else ""
        summary = f"已有正式/核实确认：{leading_label}（共 {len(active)} 条近期观察）{extra}。"
    else:
        leading_value, leading_count = ordered[0]
        dissent_count = sum(c for _, c in ordered[1:])
        leading_indep = len(indep_keys_by_val.get(leading_value, set()))
        leading_label = labels.get(leading_value, leading_value)
        if dissent_count > 0:
            status = "disputed"
            other_parts = "、".join(f"{labels.get(v, v)}（{c}条）" for v, c in ordered[1:])
            summary = f"近期现场反馈存在分歧：{leading_label}（{leading_count}条），另有 {other_parts}，建议保留备选方案。"
        elif leading_indep >= 2:
            status = "corroborated"
            summary = f"近期有 {leading_indep} 个独立来源均反馈「{leading_label}」，可作为当前现场参考（不替代官方公告）。"
        else:
            status = "reported"
            summary = f"近期有 {leading_count} 条待印证反馈「{leading_label}」，建议临行前复核或继续求证。"

    effective_ttl = _ttl_minutes(obs_type, leading_value)
    return FieldPulseSummary(
        venue_id=venue_id,
        spot_id=spot_id,
        obs_type=obs_type,
        status=status,
        total_valid=len(active),
        independent_sources=len(all_indep),
        leading_value=leading_value,
        leading_count=leading_count,
        dissent_count=dissent_count,
        breakdown=dict(counts),
        latest_observed_at=active[0]["observed_at"],
        freshness_window_minutes=effective_ttl,
        summary_text=summary,
    )


def create_share_card(
    db: sqlite3.Connection,
    *,
    owner_session: str,
    body: ShareCardCreateInput,
) -> ShareCardPublicView:
    """创建与个人行程物理隔离的群聊求证卡。"""
    share_id = secrets.token_urlsafe(12)
    now = _now()
    expires = now + timedelta(hours=body.ttl_hours)
    venue_label = VENUE_LABELS[body.venue_id]
    spot_label = SPOT_LABELS[body.spot_id]
    window_label = TIME_WINDOW_LABELS[body.time_window]
    question_text = SHARE_QUESTION_TEMPLATES[body.question_type].format(
        venue=venue_label, spot=spot_label, window=window_label
    )
    options = [{"value": k, "label": v} for k, v in ALLOWED_VALUES[body.question_type].items()]

    with db:
        db.execute(
            """INSERT INTO share_verify_request
               (share_id, owner_session, decision_id, question_type, venue_id, spot_id,
                time_window, question_text, answer_options_json, status, created_at, expires_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)""",
            (
                share_id, owner_session, body.decision_id, body.question_type, body.venue_id,
                body.spot_id, body.time_window, question_text, json.dumps(options, ensure_ascii=False),
                now.isoformat(), expires.isoformat(),
            ),
        )
    return get_share_card_public(db, share_id=share_id)


def get_share_card_public(db: sqlite3.Connection, *, share_id: str) -> ShareCardPublicView:
    """公开视图：严格不含 owner_session、decision_id 或任何个人行程信息。"""
    row = db.execute(
        """SELECT share_id, question_type, venue_id, spot_id, time_window, question_text,
                  answer_options_json, status, expires_at
           FROM share_verify_request WHERE share_id=?""",
        (share_id,),
    ).fetchone()
    if not row:
        raise ServiceError("SHARE_CARD_NOT_FOUND")
    status = row["status"]
    if status == "open" and row["expires_at"] <= _now().isoformat():
        status = "expired"
    pulse = aggregate_pulse(db, venue_id=row["venue_id"], spot_id=row["spot_id"], obs_type=row["question_type"])
    return ShareCardPublicView(
        share_id=row["share_id"],
        question_type=row["question_type"],
        venue_id=row["venue_id"],
        spot_id=row["spot_id"],
        time_window=row["time_window"],
        question_text=row["question_text"],
        answer_options=json.loads(row["answer_options_json"]),
        status=status,
        expires_at=row["expires_at"],
        pulse=pulse,
    )


def respond_share_card(
    db: sqlite3.Connection,
    *,
    share_id: str,
    responder_session: str,
    obs_value: str,
    wait_bucket: str | None = None,
    visitor_type: str = "general",
) -> FieldObservationReceipt:
    """群友免登录 1 秒回答求证卡，写入带 share_id 溯源的实测并即时更新聚合。"""
    card = get_share_card_public(db, share_id=share_id)
    if card.status != "open":
        raise ServiceError("SHARE_CARD_EXPIRED")
    return record_observation(
        db,
        owner_session=responder_session,
        body=FieldObservationInput(
            venue_id=card.venue_id,
            spot_id=card.spot_id,
            obs_type=card.question_type,
            obs_value=obs_value,
            wait_bucket=wait_bucket,
            visitor_type=visitor_type,
        ),
        source_kind="share_card",
        share_id=share_id,
    )


def moderate_observation(
    db: sqlite3.Connection,
    *,
    observation_id: str,
    action: str,
    actor: str,
    reason: str,
    requester_session: str,
    is_admin: bool,
) -> ModerationResult:
    """服务端强鉴权审核：confirm 仅限管理员，revoke 仅限管理员或原提交本人撤回。"""
    row = db.execute(
        "SELECT observation_id, owner_session, venue_id, spot_id, obs_type, status FROM field_observation WHERE observation_id=?",
        (observation_id,),
    ).fetchone()
    if not row:
        raise ServiceError("OBSERVATION_NOT_FOUND")
    if action == "confirm":
        if not is_admin:
            raise ServiceError("FORBIDDEN")
        if row["status"] == "revoked":
            raise ServiceError("INVALID_OBSERVATION", "status")
    if action == "revoke" and not is_admin and row["owner_session"] != requester_session:
        raise ServiceError("FORBIDDEN")

    audit_actor = f"admin:{actor}" if is_admin else "self"
    new_status = "revoked" if action == "revoke" else "confirmed"
    log_id = secrets.token_hex(12)
    now_iso = _now().isoformat()
    with db:
        if action == "revoke":
            db.execute(
                "UPDATE field_observation SET status='revoked', confirmed_at=NULL, revoked_at=?, revoke_reason=? WHERE observation_id=?",
                (now_iso, reason, observation_id),
            )
        else:
            db.execute(
                "UPDATE field_observation SET status='confirmed', confirmed_at=? WHERE observation_id=?",
                (now_iso, observation_id),
            )
        db.execute(
            """INSERT INTO moderation_log (log_id, target_kind, target_id, action, actor, reason, created_at)
               VALUES (?, 'field_observation', ?, ?, ?, ?, ?)""",
            (log_id, observation_id, action, audit_actor, reason, now_iso),
        )
    pulse = aggregate_pulse(db, venue_id=row["venue_id"], spot_id=row["spot_id"], obs_type=row["obs_type"])
    return ModerationResult(target_id=observation_id, status=new_status, log_id=log_id, pulse=pulse)
