"""v4.2 请求、会话隔离、真实 SQLite 与离线搜索验收。"""

import json
from unittest.mock import AsyncMock

import httpx
import pytest

from app.db import connect, initialize_episodes
from app.engine import visit_graph
from app.providers.llm import LLMProvider
from app.providers.tinyfish import TinyFishSearchProvider

RATING = dict(venue="yunmicheng", target_id="interview-note", target_type="post",
              vote="outdated_or_pitfall", consent=True)
LESSON = "上次手撕算法没测边界用例，最后一题超时。"


def visit(client, message, **options):
    body = {"user_message": message, "use_live_llm": False, "auto_fetch_community": False}
    response = client.post("intent/orchestrate", json=body | options)
    assert response.status_code == 200, response.text
    return response.json()


def rows(client, sql="SELECT rowid, * FROM visit_episode ORDER BY rowid"):
    return client.portal.call(lambda: [dict(row) for row in client.app.state.db.execute(sql)])


def rate(client, comment=LESSON, **options):
    result = client.post("experiences/rate", json=RATING | {"comment": comment} | options)
    assert result.status_code == 201 and result.json()["status"] == "pending_review"


def test_idempotent_upgrade_of_existing_episodes():
    db = connect()
    try:
        db.executescript("""
            CREATE TABLE visit_episode(episode_id TEXT PRIMARY KEY, owner_session TEXT, month_key TEXT,
                event_date TEXT, city TEXT, reusable_lesson TEXT);
            INSERT INTO visit_episode VALUES ('old','owner','2026-05','2026-05-02','杭州','复盘项目');
        """)
        initialize_episodes(db)
        initialize_episodes(db)
        assert tuple(db.execute("SELECT episode_status, knowledge_json, city, reusable_lesson FROM visit_episode")
                     .fetchone()) == ("planned", "{}", "杭州", "复盘项目")
    finally:
        db.close()


@pytest.mark.parametrize("local", [True, False])
def test_draft_then_update_in_place_without_self_recall_or_double_budget(v2_client, monkeypatch, local):
    if local:
        monkeypatch.setattr(visit_graph, "_GRAPH", None)
    client = v2_client
    text = "今天去南京面试算法岗，住一晚"
    first = visit(client, text)
    episode = first["episode_id"]
    assert first["clarification"]["missing_slot"] == "company"
    draft, = rows(client)
    assert draft["episode_status"] == "draft" and draft["episode_id"] == episode
    assert client.get("memory/timeline-summary").json()["total_visits"] == 0
    pick = first["clarification"]["options"][0]
    assert not pick["from_memory"] and "中兴通讯" in pick["label"]
    second = visit(client, text + pick["append_text"], episode_id=episode, custom_post_text="仅此一次的原帖")
    assert second["episode_id"] == episode and second["clarification"] is None
    assert second["recalled_memories"] == []
    plan, = rows(client)
    assert plan["rowid"] == draft["rowid"] and plan["created_at"] == draft["created_at"]
    assert plan["target_company"] == "中兴通讯" and plan["target_role"] == "算法"
    assert plan["episode_status"] == "planned"
    assert plan["estimated_budget"] == draft["estimated_budget"] > 0
    recap = client.get("memory/timeline-summary").json()
    assert recap["total_visits"] == 1 and recap["monthly_recaps"][0]["total_budget"] == plan["estimated_budget"]
    knowledge = json.loads(plan["knowledge_json"])
    assert set(knowledge) == {"prep_methods", "top_sources", "food_tip", "lodging_tip", "user_feedback"}
    assert knowledge["prep_methods"] and knowledge["food_tip"] and knowledge["lodging_tip"]
    assert set(knowledge["top_sources"][0]) == {"title", "url"} and knowledge["user_feedback"] is None
    assert "仅此一次的原帖" not in str(plan)
    third = visit(client, "后天去南京华为面试后端岗，不住酒店", episode_id=episode)
    assert third["recalled_memories"] == []
    updated, = rows(client)
    assert updated["target_company"] == "华为" and updated["target_role"] == "后端"
    assert updated["estimated_budget"] < plan["estimated_budget"] and updated["event_date"] > plan["event_date"]
    assert updated["knowledge_json"] != plan["knowledge_json"]


def test_short_answers_keep_times_costs_and_city_choice(v2_client):
    client = v2_client
    first = visit(client, "后天下午三点去南京面试算法岗，自己订酒店住两晚")
    before, = rows(client)
    reply = visit(client, "中兴通讯", episode_id=first["episode_id"])
    after, = rows(client)
    assert first["intent"]["context"] == reply["intent"]["context"]
    assert reply["intent"]["hotel_self_booked"] and before["estimated_budget"] == after["estimated_budget"]
    assert reply["clarification"] is None
    city = visit(client, "去上海面试算法岗")
    answer = city["clarification"]["options"][0]["append_text"]
    general = visit(client, answer, episode_id=city["episode_id"])
    assert general["clarification"]["missing_slot"] == "company"
    confirmed = visit(client, "华为", episode_id=city["episode_id"])
    assert confirmed["clarification"] is None and confirmed["intent"]["requested_city"] == "上海"


def test_feedback_changes_same_prompt_and_prioritizes_experience(v2_client):
    client = v2_client
    query = "明天去南京面试"
    cold = visit(client, query)
    assert not cold["recalled_memories"] and not cold["clarification"]["options"][0]["from_memory"]
    old = visit(client, "2026年6月2日去南京中兴通讯面试算法岗")
    newer = visit(client, "今天在南京华为面试算法岗")
    assert cold["episode_id"] not in [m["episode_id"] for m in newer["recalled_memories"]]
    rate(client, episode_id=old["episode_id"])
    rating, = rows(client, "SELECT status, safe_comment FROM experience_rating")
    assert rating == {"status": "pending_review", "safe_comment": LESSON}
    _, completed, untouched = rows(client)
    assert completed["episode_status"] == "completed_feedback" and LESSON in completed["reusable_lesson"]
    assert json.loads(completed["knowledge_json"])["user_feedback"] == LESSON
    assert untouched["episode_status"] == "planned"
    warm = visit(client, query)
    assert [m["episode_id"] for m in warm["recalled_memories"]] == [old["episode_id"], newer["episode_id"]]
    memory = warm["recalled_memories"][0]
    assert memory["episode_status"] == "completed_feedback" and "亲历" in memory["match_reason"]
    assert "手撕" in memory["applied_adjustment"] and "边界" in memory["applied_adjustment"]
    assert warm["hybrid_summary"] != cold["hybrid_summary"]
    assert all(token in warm["hybrid_summary"] for token in ["6月", "中兴通讯", "教训", memory["applied_adjustment"]])
    prompt = warm["clarification"]
    assert prompt["missing_slot"] == "company" and warm["intent"]["target_company"] is None
    choice = prompt["options"][0]
    assert choice["from_memory"] and "6月" in choice["label"] and "中兴通讯" in choice["label"]
    reply = visit(client, choice["append_text"], episode_id=warm["episode_id"])
    assert reply["intent"]["target_company"] == "中兴通讯" and reply["clarification"]["missing_slot"] == "role"
    role = reply["clarification"]["options"][0]
    assert role["from_memory"] and "算法" in role["label"]
    final = visit(client, role["append_text"], episode_id=warm["episode_id"])
    assert final["intent"]["target_company"] == "中兴通讯" and final["intent"]["target_role"] == "算法"
    assert final["clarification"] is None


def test_same_day_feedback_and_replan_preserve_user_lesson(v2_client):
    client = v2_client
    text = "今天去南京华为面试后端岗"
    episode = visit(client, text)["episode_id"]
    rate(client, "错过班车等了很久，最好提前看班次。", target_type="shuttle")
    again = visit(client, text, episode_id=episode)
    assert not again["recalled_memories"]
    row, = rows(client)
    assert row["episode_status"] == "completed_feedback" and "错过班车" in json.loads(row["knowledge_json"])["user_feedback"]
    next_visit = visit(client, text)
    assert next_visit["recalled_memories"][0]["episode_id"] == episode
    assert "不依赖接驳" in next_visit["hybrid_summary"]


def test_foreign_id_never_updates_or_falls_back_to_latest(v2_client):
    client = v2_client
    foreign = visit(client, "今天去中兴通讯面试算法岗")["episode_id"]
    client.cookies.clear()
    mine = visit(client, "明天去南京面试", episode_id=foreign)
    assert mine["episode_id"] != foreign and mine["recalled_memories"] == []
    assert not any(o["from_memory"] for o in mine["clarification"]["options"])
    rate(client, episode_id=foreign)
    rate(client, episode_id="missing")
    assert [e["episode_status"] for e in rows(client)] == ["planned", "draft"]
    rate(client)
    assert [e["episode_status"] for e in rows(client)] == ["planned", "completed_feedback"]


@pytest.mark.parametrize("comment", [None, "  ", "现场需要排队，电话13800138000", "我叫张三，排队很长", "！！！"])
def test_unusable_comment_does_not_become_personal_experience(v2_client, comment):
    visit(v2_client, "去华为面试Java岗")
    initial = rows(v2_client)
    rate(v2_client, comment)
    assert rows(v2_client) == initial
    assert v2_client.post("experiences/rate", json=RATING | {"comment": "加我微信包入住"}).status_code == 422
    assert rows(v2_client) == initial


@pytest.mark.parametrize("city", "上海 北京 杭州 深圳 广州 苏州 成都 武汉 西安 合肥 重庆 天津 青岛 长沙 厦门".split())
def test_out_of_area_city_never_becomes_company_or_nanjing_trip(v2_client, city):
    result = visit(v2_client, f"去{city}面试算法岗")
    intent = result["intent"]
    assert intent["requested_city"] == city and not intent["city_supported"]
    assert intent["target_company"] is None and intent["target_role"] == "算法"
    assert intent["context"]["city"] == city and intent["context"]["destination"] is None
    assert not result["route_plan"]["shuttle_active"] and not result["route_plan"]["stations"]
    assert f"暂未接入{city}" in result["route_plan"]["shuttle_status_label"]
    assert result["clarification"]["missing_slot"] == "city" and result["role_prep_brief"]["prep_methods"]
    assert not any(word in str(result) for word in ("云密城", "天隆寺", "宁青驿站", "SHUTTLE_CANDIDATE"))
    row, = rows(v2_client)
    assert row["city"] == city and row["episode_status"] == "draft" and "天隆寺" not in str(row)


@pytest.mark.parametrize("local", [True, False])
def test_cross_city_only_queries_target_and_reuses_interview_prep(v2_client, mock_http, monkeypatch, local):
    if local:
        monkeypatch.setattr(visit_graph, "_GRAPH", None)
    client, state = v2_client, v2_client.app.state
    visit(client, "今天在南京中兴通讯面试算法岗")
    rate(client)
    queries = []

    def respond(request):
        queries.append(request.url.params["query"])
        return httpx.Response(200, json={"results": [{
            "title": "上海中兴通讯算法岗面试", "snippet": "一面手撕算法，项目深挖。",
            "url": "https://www.nowcoder.com/post/123?ref=private",
        }]})

    mock_http(respond)
    state.tinyfish = TinyFishSearchProvider("https://search.invalid", "mock")
    message = "明天从南京去上海中兴通讯面试算法岗，住一晚查接驳"
    with monkeypatch.context() as scoped:
        local_provider = AsyncMock()
        scoped.setattr(state.route, "route", local_provider)
        scoped.setattr(state.weather, "snapshot", local_provider)
        scoped.setattr(state.community, "fetch", local_provider)
        scoped.setattr(state.company_intel, "fetch", local_provider)
        result = visit(client, message, auto_fetch_community=True)
        local_provider.assert_not_awaited()
    assert len(queries) == 1 and "上海 中兴通讯 算法 面试经验" in queries[0] and "南京" not in queries[0]
    assert {"memory_recall", "tinyfish_search_node"} <= set(result["graph_nodes"])
    assert result["role_prep_brief"]["source_count"] == 1 and "手撕" in result["hybrid_summary"]
    assert "跨城市" in result["recalled_memories"][0]["match_reason"]
    assert "天隆寺" not in result["hybrid_summary"] and "宁青驿站" not in str(result["plan"])
    knowledge = json.loads(rows(client)[-1]["knowledge_json"])
    assert knowledge["top_sources"][0]["url"] == "https://www.nowcoder.com/post/123"
    assert "ref=private" not in str(knowledge)
    ref = result["plan"]["plan_ref"]
    recalc = client.post("plan/recalculate", json={"plan_ref": ref, "base_revision": 1,
                                                   "context": result["intent"]["context"]})
    assert recalc.status_code == 200 and "天隆寺" not in recalc.text
    preview = client.post("plan/push", json={"plan_ref": ref, "channel": "markdown_preview"})
    assert preview.status_code == 200 and "LOCATION:上海" in preview.json()["ics_content"]
    assert "云密城" not in preview.text
    general, switch = result["clarification"]["options"]
    continued = visit(client, message + general["append_text"], episode_id=result["episode_id"])
    assert continued["clarification"] is None and not continued["intent"]["city_supported"]
    switched = visit(client, message + switch["append_text"], episode_id=result["episode_id"])
    assert switched["intent"]["city_supported"] and switched["intent"]["requested_city"] == "南京"


def test_llm_city_hallucination_corrected_and_origin_disambiguated(v2_client):
    llm = v2_client.app.state.llm = LLMProvider("https://model.invalid", "mock", "demo")
    llm.chat_json = AsyncMock(return_value=dict(
        purpose="interview", target_company="上海", requested_city="南京", needs_lodging=False,
        hotel_self_booked=False, asks_food=False, asks_community=False, asks_policy=False))
    result = visit(v2_client, "去上海面试算法岗", use_live_llm=True)
    intent = result["intent"]
    assert intent["source"] == "llm" and intent["requested_city"] == "上海" and intent["target_company"] is None
    local = visit(v2_client, "从上海出发，去南京面试算法岗")
    assert local["intent"]["city_supported"] and local["intent"]["target_company"] is None


def test_role_preference_can_be_chosen_without_silent_fill(v2_client):
    assert v2_client.post("memory/preferences", json={"content": "研发岗面试"}).status_code == 201
    result = visit(v2_client, "明天去南京华为面试")
    assert result["intent"]["target_role"] is None
    prompt = result["clarification"]
    assert prompt["missing_slot"] == "role" and prompt["options"][0]["from_memory"]
    assert "研发" in prompt["options"][0]["append_text"]
    assert visit(v2_client, "去南京参加会议")["clarification"] is None


def test_explicit_last_company_and_role_do_not_use_future_or_draft(v2_client):
    visit(v2_client, "今天去南京华为面试后端岗")
    visit(v2_client, "后天去南京中兴通讯面试算法岗")
    visit(v2_client, "今天去南京面试产品岗")
    result = visit(v2_client, "明天去南京面试，沿用上次的公司，还是上次的岗位")
    assert result["intent"]["target_company"] == "华为" and result["intent"]["target_role"] == "后端"
    assert result["clarification"] is None


def test_feedback_transaction_rolls_back_pending_row_on_update_failure(v2_client):
    client = v2_client
    visit(client, "今天去南京华为面试后端岗")
    client.portal.call(lambda: client.app.state.db.executescript("""
        CREATE TRIGGER reject_feedback BEFORE UPDATE ON visit_episode
        BEGIN SELECT RAISE(ABORT, 'offline failure'); END;
    """))
    result = client.post("experiences/rate", json=RATING | {"comment": LESSON})
    assert result.status_code == 503
    assert rows(client, "SELECT * FROM experience_rating") == []
    assert rows(client)[0]["episode_status"] == "planned"
