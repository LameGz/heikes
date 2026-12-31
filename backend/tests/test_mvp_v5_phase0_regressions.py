"""MVP v5 Phase 0 止血回归测试：覆盖全部 P0/P1 审计实测缺陷、权限/隐私边界与真实闭环。"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.engine.extract import extract_local
from app.engine.verify import verify_claims
from app.main import create_app
from app.memory.port import NullMemoryAdapter
from app.schemas.visit import Eligibility, VisitContext


def _eligible_ctx(**updates) -> VisitContext:
    data = dict(
        purpose="interview",
        arrival_at="2026-12-21T06:00:00+08:00",
        event_at="2026-12-21T10:00:00+08:00",
        boarding_at="2026-12-21T08:00:00+08:00",
        needs_lodging=True,
        check_in="2026-12-21",
        days=5,
        tier="A",
        eligibility=Eligibility(
            work="job_search", age_band="under35", degree="college_plus",
            full_time=True, grad="within3", local_school=False,
            family_owns=False, family_rents=False, family_dorm=False,
            quota_year=2026, applications=0, used_a=0, used_b=0,
        ),
    )
    data.update(updates)
    return VisitContext(**data)


def _dispatch(client, message, **kwargs):
    resp = client.post("router/dispatch", json={"user_message": message, **kwargs})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _count(client, table: str) -> int:
    return client.portal.call(
        lambda: client.app.state.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    )


# ===== 1. Stage 0 引用、多句引号、否定修正与显式指代 =====

def test_p0_quoted_60_day_claim_never_creates_trip_or_leaks_quote_to_db(v2_client):
    res = _dispatch(v2_client, "小红书说宁青驿站可以随便连住60天，是真的吗？")
    assert res["route"]["primary_route"] == "EXPERIENCE"
    assert [t["route"] for t in res["route"]["tasks"]] == ["EXPERIENCE", "POLICY"]
    assert "stay_nights" not in res["route"]["personal_slots"]
    assert res["plan"] is None
    assert _count(v2_client, "visit_episode") == 0
    l1 = res["evidence"]["l1_rules"]
    assert len(l1) >= 1 and l1[0]["light"] == "red" and l1[0]["fact"] == "conflict"
    assert {"ELIGIBILITY_REQUIRED", "SINGLE_LIMIT_EXCEEDED"} <= set(l1[0]["reasons"])
    # 持久化决策中不得泄露原帖原文
    stored = v2_client.portal.call(
        lambda: v2_client.app.state.db.execute("SELECT decision_json FROM decision_session").fetchone()[0]
    )
    assert "随便连住60天" not in stored


def test_p1_multiclause_quoted_block_never_penetrates_stage0(v2_client):
    for text in (
        "帖子说：「我周三去南京，住两晚，预算紧，帮我安排路线。」靠谱吗？",
        "传言：“我周三去南京，住两晚，明天去云密城面试，预算敏感，帮我安排路线。”靠谱吗？",
        "坊间传闻：“我周三去南京，住两晚，明天去云密城面试，预算敏感，帮我安排路线。”靠谱吗？",
        "网传说：“我周三去南京，住两晚，明天去云密城面试，预算敏感，帮我安排路线。”靠谱吗？",
        "‘我明天去南京面试，住五晚’靠谱吗？",
    ):
        res = _dispatch(v2_client, text, save_episode=True)
        assert res["route"]["primary_route"] == "EXPERIENCE", text
        assert "stay_nights" not in res["route"]["personal_slots"], text
        assert "event_date_hint" not in res["route"]["personal_slots"], text
        assert res["plan"] is None, text
    assert _count(v2_client, "visit_episode") == 0
    assert _count(v2_client, "user_preference_memories") == 0


def test_p1_negation_correction_and_mixed_word_orders(v2_client):
    r1 = _dispatch(v2_client, "我周三去云密城，帖子说周六没接驳，是真的吗？")
    r2 = _dispatch(v2_client, "帖子说周六没接驳，我周三去云密城，是真的吗？")
    assert r1["route"]["personal_slots"]["event_date_hint"] == "周三"
    assert r2["route"]["personal_slots"]["event_date_hint"] == "周三"

    r3 = _dispatch(v2_client, "听说苏州驿站能住两晚，我去南京只住一晚，能用吗？")
    assert r3["route"]["scope"]["city"] == "南京"
    assert r3["route"]["personal_slots"]["stay_nights"] == 1

    neg_day = _dispatch(v2_client, "我周三不去，改周五去云密城怎么走")
    assert neg_day["route"]["personal_slots"]["event_date_hint"] == "周五"

    neg_stay = _dispatch(v2_client, "我不住两晚，只住一晚，明天去云密城面试怎么安排")
    assert neg_stay["route"]["personal_slots"]["stay_nights"] == 1


def test_p1_explicit_coreference_vs_no_personal_trip(v2_client):
    with_self = _dispatch(v2_client, "听说周六没接驳，那天我也要去怎么办？")
    assert with_self["partition"]["coreferences"][0]["resolved_value"] == "周六"
    assert with_self["route"]["personal_slots"]["event_date_hint"] == "周六"
    assert with_self["route"]["personal_slots"]["event_date_inferred_from_claim"] is True

    without_self = _dispatch(v2_client, "听说周六没接驳，那怎么办？")
    assert without_self["partition"]["coreferences"] == []
    assert "event_date_hint" not in without_self["route"]["personal_slots"]


# ===== 2. 纯政策查询 Fast Path & 模糊输入 CLARIFY =====

def test_p0_pure_policy_query_fast_path_and_clarify_branch(v2_client):
    res = _dispatch(v2_client, "南京面试补贴1000元还有吗？")
    assert res["route"]["primary_route"] == "POLICY"
    assert res["route"]["execution"]["fast_path"] is True
    assert res["plan"] is None and res["route_plan"] is None and res["weather_snapshot"] is None
    assert _count(v2_client, "visit_episode") == 0
    assert any(f["rule_id"] == "CASH" and f["status"] == "expired" for f in res["policy_facts"])

    greeting = _dispatch(v2_client, "你好")
    assert greeting["route"]["control_action"] == "CLARIFY"
    assert greeting["route"]["response_mode"] == "clarify"
    assert greeting["plan"] is None


# ===== 3. 确定性核验 9 项完整矩阵（消灭全部误绿灯与误杀） =====

@pytest.mark.parametrize(("text", "expected_fact", "expected_light", "expected_reason"), [
    ("宁青驿站一类我住了3天", "verified", "green", None),
    ("宁青驿站一类单次最多3天", "conflict", "red", "LIMIT_MISMATCH"),
    ("宁青驿站一类单次仅限3天", "conflict", "red", "LIMIT_MISMATCH"),
    ("南京出发去苏州驿站一类免费住5天", "needs_check", "yellow", "OUT_OF_COVERAGE_CITY"),
    ("天隆寺接驳车周六早上8点有", "conflict", "red", "NOT_DAILY"),
    ("天隆寺接驳车周六早上8点可以坐", "conflict", "red", "NOT_DAILY"),
    ("天隆寺接驳车周六早上8点有班车", "conflict", "red", "NOT_DAILY"),
    ("天隆寺接驳车周六早上8点可以乘坐", "conflict", "red", "NOT_DAILY"),
    ("天隆寺接驳车周六早上8点有一班车", "conflict", "red", "NOT_DAILY"),
    ("天隆寺免费接驳车周末不停运", "conflict", "red", "NOT_DAILY"),
    ("天隆寺接驳车工作日每隔5分钟发一班", "needs_check", "yellow", "CHECK_HEADWAY"),
    ("天隆寺接驳车工作日8:03准时发车", "needs_check", "yellow", "CHECK_SCHEDULE"),
    ("天隆寺接驳车工作日8:03有一班", "needs_check", "yellow", "CHECK_SCHEDULE"),
    ("天隆寺接驳车工作日8:03有一趟", "needs_check", "yellow", "CHECK_SCHEDULE"),
    ("天隆寺接驳车工作日8点03分发车", "needs_check", "yellow", "CHECK_SCHEDULE"),
    ("天隆寺接驳车工作日8点03分开车", "needs_check", "yellow", "CHECK_SCHEDULE"),
    ("天隆寺免费接驳车工作日8:03到9:17运营", "needs_check", "yellow", "CHECK_SCHEDULE"),
    ("赣州青年驿站一类单次最多5天", "needs_check", "yellow", "OUT_OF_COVERAGE_CITY"),
    ("赣州市的青年驿站一类单次最多5天", "needs_check", "yellow", "OUT_OF_COVERAGE_CITY"),
    ("天隆寺免费接驳车工作日07:30到09:30运营", "verified", "green", None),
    ("天隆寺接驳车早上8点上车去10点面试", "verified", "green", None),
    ("天隆寺接驳晚上11点有车", "conflict", "red", "CLAIM_TIME_OUT_OF_WINDOW"),
    ("我在苏州驿站免费住两天", "needs_check", "yellow", "OUT_OF_COVERAGE_CITY"),
])
def test_p0_verifier_full_matrix_no_false_greens_or_false_reds(catalog, text, expected_fact, expected_light, expected_reason):
    claims = extract_local(text)
    assert claims, f"Failed to extract claim from: {text}"
    verdicts = verify_claims(claims, _eligible_ctx(), catalog)
    assert any(
        v.fact == expected_fact
        and v.light == expected_light
        and (expected_reason is None or expected_reason in v.reasons)
        for v in verdicts
    ), verdicts


# ===== 4. 严格禁止落库：no_save / 假设 / 代人查询零写入（含 decision_session） =====

@pytest.mark.parametrize("text", [
    "周三去南京云密城面试，预算紧，帮我安排路线，别保存行程",
    "周三去南京云密城面试，预算紧，帮我安排路线，别保存",
    "我朋友预算敏感，他下周去南京住一晚。我只帮他查政策。",
    "假如我预算敏感，住两晚怎么省钱？请别记住这些。",
    "假如我在南京住两晚要多少钱？先别记入行程",
])
def test_p0_no_save_hypothetical_for_friend_zero_db_writes(v2_client, text):
    res = _dispatch(v2_client, text, save_episode=True)
    assert res["route"]["execution"]["allow_episode_write"] is False
    assert res["route"]["execution"]["allow_memory_learn"] is False
    assert res["persisted_episode_id"] is None
    assert res["decision_id"].startswith("ephemeral:")
    assert _count(v2_client, "visit_episode") == 0
    assert _count(v2_client, "user_preference_memories") == 0
    assert _count(v2_client, "decision_session") == 0


# ===== 5. 跨城混合核验、独立原帖作用域、verify 模式、南京非云密城与 UPDATE 继承 =====

def test_p1_cross_city_mixed_verify_quoted_scope_verify_mode_and_other_district(v2_client):
    # 跨城混合核验+攻略不 500，且绝不生成南京云密城 plan！
    mixed = _dispatch(v2_client, "去赣州面试，听说宁青驿站可以住5天，是真的吗？帮我安排路线")
    assert mixed["route"]["scope"]["city"] == "赣州"
    assert mixed["plan"] is None and mixed["route_plan"] is None
    assert len(mixed["evidence"]["l1_rules"]) >= 1

    # 独立原帖作用域为苏州，不返回南京宁青驿站政策，且不把苏州写入 personal_slots
    suzhou_quote = _dispatch(v2_client, "帮我核验", quoted_post_text="苏州面试补贴1000元还能领")
    assert suzhou_quote["route"]["scope"]["city"] == "苏州"
    assert "city" not in suzhou_quote["route"]["personal_slots"]
    assert not any(f["rule_id"] == "NQ" for f in suzhou_quote["policy_facts"])
    assert suzhou_quote["evidence"]["l1_rules"][0]["fact"] == "needs_check"

    # verify 模式直接输入外地或本地无引述前缀原句，L1 正常核验，不被 UNSUPPORTED 提前拦截
    direct_verify = _dispatch(v2_client, "宁青驿站一类单次最多3天", mode_hint="verify")
    assert len(direct_verify["evidence"]["l1_rules"]) >= 1
    assert direct_verify["evidence"]["l1_rules"][0]["light"] == "red"

    suzhou_direct = _dispatch(v2_client, "苏州面试补贴1000元还能领", mode_hint="verify")
    assert suzhou_direct["route"]["primary_route"] == "EXPERIENCE"
    assert len(suzhou_direct["evidence"]["l1_rules"]) >= 1
    assert suzhou_direct["evidence"]["l1_rules"][0]["fact"] == "needs_check"

    # 南京江宁开发区不生成云密城行动卡或路线
    jiangning = _dispatch(v2_client, "下周一上午10点去南京江宁开发区参加会议，帮我安排一下")
    assert jiangning["route"]["scope"]["city"] == "南京"
    assert jiangning["route"]["scope"]["venue_id"] is None
    assert jiangning["plan"] is None and jiangning["route_plan"] is None


def test_p1_update_merges_previous_persisted_decision_without_llm(v2_client):
    first = _dispatch(v2_client, "周三从南京南站去云密城参加黑客松，住两晚")
    dec_id = first["decision_id"]
    assert first["input_revision"] == 1
    assert first["route"]["personal_slots"]["arrival_hub"] == "南京南站"
    assert first["route"]["personal_slots"]["stay_nights"] == 2

    updated = _dispatch(v2_client, "改到周五", decision_id=dec_id, use_live_llm=True)
    assert updated["decision_id"] == dec_id
    assert updated["input_revision"] == 2
    assert updated["route"]["control_action"] == "UPDATE"
    assert updated["route"]["personal_slots"]["event_date_hint"] == "周五"
    assert updated["route"]["personal_slots"]["arrival_hub"] == "南京南站"
    assert updated["route"]["personal_slots"]["stay_nights"] == 2
    assert updated["route"]["scope"]["purpose"] == "hackathon"
    assert v2_client.app.state.llm.call_count == 0

    # 改成不住酒店 -> 清除旧 stay_nights，实际计划不安排住宿
    no_stay = _dispatch(v2_client, "改成不住酒店，当天往返", decision_id=dec_id)
    assert "stay_nights" not in no_stay["route"]["personal_slots"]
    assert no_stay["route"]["personal_slots"]["needs_lodging"] is False
    assert no_stay["plan"]["cards"]["before_departure"]["stay"] == []

    # 改到南京江宁开发区 -> 清除旧云密城 venue_id，绝不沿用云密城计划！
    to_jn = _dispatch(v2_client, "改到南京江宁开发区面试", decision_id=dec_id)
    assert to_jn["route"]["scope"]["city"] == "南京"
    assert to_jn["route"]["scope"]["venue_id"] is None
    assert "NANJING_NON_YUNMICHENG_DISTRICT" in to_jn["route"]["reasons"]
    assert to_jn["plan"] is None and to_jn["route_plan"] is None

    # 江宁开发区首轮后再改到周五 -> 依然保持非云密城守卫！
    jn_first = _dispatch(v2_client, "下周一上午10点去南京江宁开发区参加会议，帮我安排一下")
    jn_upd = _dispatch(v2_client, "改到周五", decision_id=jn_first["decision_id"])
    assert jn_upd["route"]["scope"]["venue_id"] is None
    assert "NANJING_NON_YUNMICHENG_DISTRICT" in jn_upd["route"]["reasons"]
    assert jn_upd["plan"] is None and jn_upd["route_plan"] is None

    # 改到苏州 -> 退出南京云密城，不返回云密城计划
    to_suzhou = _dispatch(v2_client, "改到苏州面试", decision_id=dec_id)
    assert to_suzhou["route"]["scope"]["city"] == "苏州"
    assert to_suzhou["plan"] is None and to_suzhou["route_plan"] is None


# ===== 6. 权限/隐私/确认反转/时效与重启恢复真实闭环 =====

def test_p0_share_card_enum_whitelist_blocks_free_text_pii(v2_client):
    bad = v2_client.post("social/share-cards", json={
        "question_type": "gate_access",
        "venue_id": "张三去华为南研所面试",
        "spot_id": "east_gate",
        "time_window": "today_morning",
    })
    assert bad.status_code == 422

    bad_window = v2_client.post("social/share-cards", json={
        "question_type": "gate_access",
        "venue_id": "yunmicheng",
        "spot_id": "east_gate",
        "time_window": "明天早上9点张三面试华为",
    })
    assert bad_window.status_code == 422


def test_p0_social_auth_confirmed_immunity_ttl_dedupe_and_restart(tmp_path):
    db_file = tmp_path / "mvp_v5_secure.db"
    admin_secret = "test-admin-secret-token"
    app1 = create_app(Settings(database=db_file, open_meteo_enabled=False, admin_api_token=admin_secret))

    with TestClient(app1, base_url="http://testserver/api/v1/") as client:
        # 拒绝未来时间戳（即使仅超前 4 分钟）伪造实况
        future_ts = (datetime.now(UTC) + timedelta(minutes=4)).isoformat()
        bad_obs = client.post("social/observations", json={
            "venue_id": "yunmicheng", "spot_id": "east_gate",
            "obs_type": "queue", "obs_value": "no_queue", "observed_at": future_ts,
        })
        assert bad_obs.status_code == 422

        # 入口临时关闭采用 4 小时（240 分钟）时效，聚合 freshness_window_minutes 同步返回 240
        closed_obs = client.post("social/observations", json={
            "venue_id": "yunmicheng", "spot_id": "west_gate",
            "obs_type": "gate_access", "obs_value": "closed",
        })
        assert closed_obs.status_code == 201
        obs_closed_id = closed_obs.json()["observation_id"]
        assert closed_obs.json()["pulse"]["freshness_window_minutes"] == 240
        exp_dt = datetime.fromisoformat(closed_obs.json()["expires_at"])
        assert 235 <= (exp_dt - datetime.now(UTC)).total_seconds() / 60 <= 245

        # 未带管理员凭据的 confirm 必须 403
        assert client.post(
            f"social/observations/{obs_closed_id}/confirm",
            json={"actor": "hacker", "reason": "伪造官方确认"},
        ).status_code == 403

        # 先由用户 A 提交 walk_in 并被管理员确认，随后用户 B 提交 closed 并被管理员更晚确认
        sid_a = client.cookies["fm_sid"]
        client.cookies.set("fm_sid", "a" * 64)
        obs_walk = client.post("social/observations", json={
            "venue_id": "yunmicheng", "spot_id": "west_gate",
            "obs_type": "gate_access", "obs_value": "walk_in",
        }).json()["observation_id"]
        assert client.post(
            f"social/observations/{obs_walk}/confirm",
            headers={"X-Admin-Token": admin_secret},
            json={"actor": "ops_admin", "reason": "早间开放"},
        ).status_code == 200

        # 管理员更晚确认西门关闭
        client.cookies.set("fm_sid", sid_a)
        ok_conf = client.post(
            f"social/observations/{obs_closed_id}/confirm",
            headers={"X-Admin-Token": admin_secret},
            json={"actor": "ops_admin", "reason": "物业公告临时施工"},
        )
        assert ok_conf.status_code == 200 and ok_conf.json()["status"] == "confirmed"
        assert ok_conf.json()["pulse"]["leading_value"] == "closed"

        # 关键防翻转：早先被确认过的用户 A 以普通身份同值重投 walk_in，绝不能刷新 confirmed_at 把最新官方 closed 翻转成 walk_in！
        client.cookies.set("fm_sid", "a" * 64)
        resubmit_a = client.post("social/observations", json={
            "venue_id": "yunmicheng", "spot_id": "west_gate",
            "obs_type": "gate_access", "obs_value": "walk_in",
        })
        assert resubmit_a.status_code == 201
        assert resubmit_a.json()["pulse"]["status"] == "confirmed"
        assert resubmit_a.json()["pulse"]["leading_value"] == "closed"

        # 关键防翻转 B：原提交者 B 用过期的 observed_at（-5小时）同值重投 closed，绝不能刷新已确认记录导致其提前过期退出聚合！
        client.cookies.set("fm_sid", sid_a)
        tamper_b = client.post("social/observations", json={
            "venue_id": "yunmicheng", "spot_id": "west_gate",
            "obs_type": "gate_access", "obs_value": "closed",
            "observed_at": (datetime.now(UTC) - timedelta(hours=5)).isoformat(),
        })
        assert tamper_b.status_code == 201
        assert tamper_b.json()["deduplicated"] is True
        assert tamper_b.json()["pulse"]["status"] == "confirmed"
        assert tamper_b.json()["pulse"]["leading_value"] == "closed"

        # 两个普通匿名用户提交相反“可直接进入”，绝对不能把已确认结论反转为“已有正式确认：可直接进入”！
        for sid in ("b" * 64, "c" * 64):
            client.cookies.set("fm_sid", sid)
            r = client.post("social/observations", json={
                "venue_id": "yunmicheng", "spot_id": "west_gate",
                "obs_type": "gate_access", "obs_value": "walk_in",
            })
            assert r.status_code == 201
            pulse = r.json()["pulse"]
            assert pulse["status"] == "confirmed"
            assert pulse["leading_value"] == "closed"
            assert "关闭" in pulse["summary_text"] and "另有" in pulse["summary_text"]

        # 匿名用户跨会话撤销他人观察 -> 403 FORBIDDEN！
        client.cookies.set("fm_sid", "d" * 64)
        assert client.post(
            f"social/observations/{obs_closed_id}/revoke",
            json={"actor": "stranger", "reason": "恶意撤销"},
        ).status_code == 403

        # 本人撤回后，管理员不能重新 confirm 已撤回记录（返回 422 而非 503）；再次重投仍正常去重
        client.cookies.set("fm_sid", sid_a)
        self_rev = client.post(
            f"social/observations/{obs_closed_id}/revoke",
            json={"actor": "me", "reason": "发错了"},
        )
        assert self_rev.status_code == 200
        re1 = client.post("social/observations", json={
            "venue_id": "yunmicheng", "spot_id": "west_gate",
            "obs_type": "gate_access", "obs_value": "reservation_required",
        })
        re2 = client.post("social/observations", json={
            "venue_id": "yunmicheng", "spot_id": "west_gate",
            "obs_type": "gate_access", "obs_value": "reservation_required",
        })
        assert re1.json()["deduplicated"] is False and re2.json()["deduplicated"] is True
        assert client.post(
            f"social/observations/{obs_closed_id}/confirm",
            headers={"X-Admin-Token": admin_secret},
            json={"actor": "ops_admin", "reason": "误操作尝试确认已撤回记录"},
        ).status_code == 422

        # 求证卡闭环 + 决策重启恢复
        q = _dispatch(client, "今天云密城东门有去过的人吗？")
        dec_id = q["decision_id"]
        share = client.post("social/share-cards", json={
            "decision_id": dec_id, "question_type": "gate_access",
            "venue_id": "yunmicheng", "spot_id": "east_gate", "time_window": "today_morning",
        })
        assert share.status_code == 201
        share_id = share.json()["share_id"]
        assert "今天上午" in share.json()["question_text"]

        client.cookies.set("fm_sid", "e" * 64)
        r_e = client.post(f"social/share-cards/{share_id}/respond", json={"obs_value": "reservation_required"})
        assert r_e.status_code == 201 and r_e.json()["pulse"]["total_valid"] == 1

    # 服务重启恢复决策
    app2 = create_app(Settings(database=db_file, open_meteo_enabled=False))
    with TestClient(app2, base_url="http://testserver/api/v1/") as client2:
        client2.cookies.set("fm_sid", sid_a)
        rec = client2.get(f"router/decisions/{dec_id}")
        assert rec.status_code == 200 and rec.json()["decision_id"] == dec_id
        # 未配置 FUMIAN_ADMIN_TOKEN 时 confirm 默认关闭返回 403 ADMIN_DISABLED
        assert client2.post(
            f"social/observations/{r_e.json()['observation_id']}/confirm",
            json={"actor": "ops", "reason": "test"},
        ).status_code == 403


# ===== 7. 读路径零写锁（preferences + timeline-summary）与真实 HTTP MemoryPort DI =====

def test_p1_readonly_endpoints_zero_write_sql_even_with_aged_preferences(v2_client):
    v2_client.post("memory/preferences", json={"content": "习惯地铁", "category": "transport", "weight": 6.0})
    old_ts = (datetime.now(UTC) - timedelta(days=3)).isoformat()
    v2_client.portal.call(
        lambda: v2_client.app.state.db.execute("UPDATE user_preference_memories SET updated_at=?", (old_ts,))
    )
    v2_client.portal.call(lambda: v2_client.app.state.db.commit())

    sql_log: list[str] = []
    v2_client.portal.call(lambda: v2_client.app.state.db.set_trace_callback(sql_log.append))
    try:
        assert v2_client.get("memory/preferences").status_code == 200
        assert v2_client.get("memory/timeline-summary").status_code == 200
    finally:
        v2_client.portal.call(lambda: v2_client.app.state.db.set_trace_callback(None))

    upper = [s.strip().upper() for s in sql_log]
    assert not any(s.startswith(("CREATE", "BEGIN", "UPDATE", "DELETE", "INSERT")) for s in upper), upper


def test_p1_memory_port_di_works_on_real_http_dispatch(v2_client):
    v2_client.app.state.memory = NullMemoryAdapter()
    # 即使 save_episode=True 也不应返回 500，且零 SQLite 偏好与行程写入
    res = _dispatch(v2_client, "明天从南京南站去云密城面试中兴算法岗，我预算敏感，怎么走", save_episode=True)
    assert res["route"]["primary_route"] == "GUIDE"
    assert res["recalled_memories"] == []
    assert res["persisted_episode_id"] is None
    assert _count(v2_client, "user_preference_memories") == 0
    assert _count(v2_client, "visit_episode") == 0
