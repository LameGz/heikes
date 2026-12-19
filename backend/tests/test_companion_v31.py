"""独立挂载 companion，所有持久化均指向临时库，模型仅走 MockTransport。"""

import json
import re
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import config
from app.api.companion import router
from app.api.middleware import install_middleware
from app.config import Settings
from app.memory import preferences as prefs

BUDGET = "/api/v1/budget/estimate"
MEMORY = "/api/v1/memory/preferences"
CHAT = "/api/v1/plan/chat"
PLAN = {
    "intent": {"target_company": "示例科技", "context": {
        "arrival_hub": "南京南站", "event_at": "2026-12-21T10:00:00+08:00",
    }},
    "route_plan": {"shuttle_active": False, "metro_line": "地铁1号线", "estimated_minutes": 31},
    "hotel_policy_advice": {"summary": "已订酒店请向主办方核对报销。"},
    "weather_snapshot": {"event": {"temperature_2m": 7, "description": "阴"}},
    "local_highlights": {"food": ["午餐可以选园区食堂。"]},
    "budget": {"total": 390, "saving_with_youth_station": 240},
    "plan": {"cards": {"interview_day": {"travel": [{"detail": "先确认访客入口"}]}}},
}


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    path = tmp_path / "preferences.db"
    monkeypatch.setenv("FUMIAN_DB", str(path))
    return path


@pytest.fixture
def app():
    application = FastAPI()
    application.include_router(router)
    return application


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


def chat(client, message, plan=PLAN, **params):
    response = client.post(CHAT, json=dict(message=message, plan_context=plan, **params))
    assert response.status_code == 200
    answer = response.json()
    assert 0 < len(answer["reply"]) <= 200
    return answer


def test_budget_toggle_and_breakdown(client):
    paid = client.post(BUDGET, json={"days": 3}).json()
    free = client.post(BUDGET, json={"days": 3, "use_youth_station": True}).json()
    assert paid["by_category"] == dict(intercity=240, local_transit=6, lodging=720, meals=225, contingency=35)
    assert paid["saving_with_youth_station"] == 0 and not paid["use_youth_station"]
    assert free["use_youth_station"] and free["by_category"]["lodging"] == 0
    assert paid["total"] - free["total"] == free["saving_with_youth_station"] == 720
    assert any("宁青驿站" in row["title"] and row["quantity"] == 3 for row in free["items"])
    for result in (paid, free):
        assert "参考估算，可点击修改单价" in result["note"]
        items = result["items"]
        assert len({row["id"] for row in items}) == len(items)
        assert all(row["amount"] == row["unit_price"] * row["quantity"] and row["removable"] for row in items)
        assert sum(row["amount"] for row in items) == result["total"] == sum(result["by_category"].values())


@pytest.mark.parametrize("hub,intercity,metro", [
    ("南京南站", 240, 6), ("南京站", 240, 8), ("禄口机场", 680, 16),
    ("南京禄口国际机场", 680, 16), ("市内出发", 0, 0), (None, 0, 0),
])
def test_budget_hubs_no_lodging_and_no_shuttle(client, hub, intercity, metro):
    data = dict(arrival_hub=hub, days=0, needs_lodging=False, use_youth_station=True,
                shuttle_active=False, purpose="exam")
    result = client.post(BUDGET, json=data).json()
    assert result["by_category"] == dict(intercity=intercity, local_transit=metro+20, lodging=0,
                                         meals=75, contingency=35)
    assert not result["use_youth_station"] and result["saving_with_youth_station"] == 0
    assert not any(row["category"] == "lodging" for row in result["items"])
    assert any("准考证" in row["title"] for row in result["items"])
    if intercity == 680:
        assert any("S1" in row["title"] for row in result["items"])


def test_memory_config_and_decay(database, monkeypatch):
    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(db_path=database), raising=False)
    monkeypatch.delenv("FUMIAN_DB")
    keep = prefs.add_memory("a", "多留换乘时间", weight=8)
    expire = prefs.add_memory("a", "尽量少走路", weight=4)
    untouched = prefs.add_memory("b", "尽量少走路", weight=4)
    now = datetime.now(UTC)
    with closing(sqlite3.connect(database)) as db, db:
        for item, days in ((keep, 10), (expire, 30), (untouched, 30)):
            db.execute("UPDATE user_preference_memories SET updated_at=? WHERE memory_id=?",
                       ((now - timedelta(days=days, hours=2)).isoformat(), item.memory_id))
    recalled = prefs.recall_top_k("a")
    assert len(recalled) == 1 and recalled[0].weight == pytest.approx(8 * 0.97**10)
    assert recalled == prefs.recall_top_k("a")
    with closing(sqlite3.connect(database)) as db:
        ids = {row[0] for row in db.execute("SELECT memory_id FROM user_preference_memories")}
        assert ids == {keep.memory_id, untouched.memory_id}
    assert prefs.recall_top_k("b") == []


def test_merge_semantics_and_weight_boundaries():
    assert prefs.add_memory("a", "喜欢坐地铁", weight=3.99) is None
    original = prefs.add_memory("a", "喜欢坐地铁", weight=4)
    duplicate = prefs.add_memory("a", "喜欢坐地铁", weight=4)
    synonym = prefs.add_memory("a", "地铁优先", weight=4)
    assert original.memory_id == duplicate.memory_id == synonym.memory_id
    assert original.weight < duplicate.weight < synonym.weight
    for _ in range(8):
        prefs.add_memory("a", "习惯地铁")
    result = prefs.recall_top_k("a")
    assert len(result) == 1 and result[0].weight == 10
    assert prefs.recall_top_k("b") == []


def test_top_k_and_clear_hidden_items(client):
    for i in range(9):
        response = client.post(MEMORY, json={"content": f"出发提前{i+1}分钟", "weight": 4+i/2})
        assert response.status_code == 201
    data = client.get(MEMORY).json()
    assert (data["top_k"], data["threshold"], data["decay_factor"]) == (6, 2.0, 0.97)
    assert [entry["weight"] for entry in data["items"]] == [8, 7.5, 7, 6.5, 6, 5.5]
    assert len(prefs.recall_top_k(client.cookies["fm_sid"], top_k=2)) == 2
    assert client.delete(MEMORY).json() == {"deleted": 9}
    assert client.get(MEMORY).json()["items"] == []


def test_crud_and_session_isolation(client, app):
    first = client.post(MEMORY, json={"content": "早餐不吃辣", "category": "food"})
    assert first.status_code == 201 and first.json()["weight"] == 6
    assert "HttpOnly" in first.headers["set-cookie"] and "samesite=lax" in first.headers["set-cookie"].lower()
    assert re.fullmatch(r"[0-9a-f]{64}", client.cookies["fm_sid"])
    path = f"{MEMORY}/{first.json()['memory_id']}"
    with TestClient(app) as other:
        other.cookies.set("fm_sid", "invalid")
        assert other.get(MEMORY).json()["items"] == []
        assert other.delete(path).status_code == 404
        assert other.post(MEMORY, json={"content": "早餐不吃辣"}).json()["memory_id"] != first.json()["memory_id"]
        assert other.delete(MEMORY).json() == {"deleted": 1}
    listing = client.get(MEMORY)
    assert listing.headers["cache-control"] == "no-store"
    assert listing.json()["items"] == [first.json()]
    assert client.delete(path).json() == {"deleted": 1}
    assert client.delete(path).status_code == 404
    assert client.delete(MEMORY).json() == {"deleted": 0}


def test_shared_session_middleware(app, database):
    app.state.startup_error = None
    app.state.settings = Settings(database=database)
    install_middleware(app, rate_limit=100)
    with TestClient(app, base_url="https://testserver") as client:
        response = client.post(CHAT, json={"message": "我习惯地铁", "plan_context": {}})
        assert len(response.headers.get_list("set-cookie")) == 1
        assert "Secure" in response.headers["set-cookie"]
        assert prefs.recall_top_k(client.cookies["fm_sid"])[0].content == "习惯地铁"
        assert "set-cookie" not in client.get(MEMORY).headers


def test_manual_and_automatic_pii_never_stored(client, database):
    for value in ["我叫张三", "张三", "微信号：user_12345", "wxid_aaaa", "联系 １３８ ００１３ ８０００",
                  "姓名：王小明", "Jane Doe", "user_12345", "张三喜欢地铁"]:
        response = client.post(MEMORY, json={"content": value})
        assert response.status_code == 422 and value not in response.text
    assert client.post(MEMORY, json={"content": "坐地铁", "category": "微信号abc123"}).status_code == 422
    result = chat(client, "我叫王小明，手机13800138000，微信号wxid_aaaa。预算敏感，优先免费驿站，习惯地铁。")
    assert set(result["used_memories"]) == {"预算敏感", "优先免费驿站", "习惯地铁"}
    with closing(sqlite3.connect(database)) as db:
        rows = db.execute("SELECT * FROM user_preference_memories").fetchall()
        assert len(rows) == 3
        assert not any(s in str(rows) for s in ("王小明", "13800138000", "wxid_aaaa", "手机", "微信号", "＊＊"))


def test_rules_and_negations():
    text = "我自己订酒店，接驳优先，研发岗面试，笔试和考试，偏好实惠餐饮"
    assert {item.content for item in prefs.extract_preferences_from_text(text)} == {
        "自订酒店", "接驳优先", "研发岗面试", "笔试/考试", "偏好实惠餐饮",
    }
    assert prefs.extract_preferences_from_text("不喜欢坐地铁，不参加考试，不想住宁青驿站，不要自订酒店") == []


def test_chat_only_learns_current_question_once_and_isolates_sessions(client, app):
    first = client.post(MEMORY, json={"content": "地铁优先"}).json()
    result = chat(client, "我喜欢坐地铁，也习惯地铁。怎么去？", history=[
        {"role": "user", "content": "自订酒店"}, {"role": "assistant", "content": "接驳优先"}])
    assert result["used_memories"] == ["地铁优先"] and "31 分钟" in result["reply"]
    stored = client.get(MEMORY).json()["items"]
    assert len(stored) == 1 and stored[0]["memory_id"] == first["memory_id"] and stored[0]["weight"] == 7
    with TestClient(app) as other:
        result = chat(other, "记得我的偏好吗？", {"session_id": client.cookies["fm_sid"]})
        assert result["used_memories"] == [] and "地铁优先" not in result["reply"]


def test_chat_across_app_restarts_and_card_only_context(client):
    result = chat(client, "我预算有限，怎么去？", PLAN["plan"])
    assert "先确认访客入口" in result["reply"]
    restarted = FastAPI()
    restarted.include_router(router)
    with TestClient(restarted, cookies={"fm_sid": client.cookies["fm_sid"]}) as other:
        assert chat(other, "还记得我的偏好吗？", {})["used_memories"] == ["预算敏感"]


def test_local_active_shuttle_and_missing_data(client):
    route = dict(origin_hub="南京站", shuttle_active=True, shuttle_window_hint="请在早高峰核对班次。")
    result = chat(client, "我预算有限，有接驳吗？", {"route_plan": route})
    assert all(fact in result["reply"] for fact in ("南京站", "可考虑免费接驳", "早高峰"))
    assert "还没有接驳信息" in chat(client, "有接驳吗？", {})["reply"]


@pytest.mark.parametrize("message,expect", [
    ("帮我改成周日", True), ("想换个公司", True), ("重新规划一下", True),
    ("别换公司，改到下周一", True), ("不需要重新规划", False), ("我不想改成周日", False),
    ("周日接驳开吗？", False), ("公司几点开始面试？", False),
])
def test_replan_does_not_change_plan(client, message, expect):
    result = chat(client, message, use_live_llm=False)
    assert result["source"] == "local" and result["suggest_replan"] is expect
    if expect:
        assert "还没变" in result["reply"]


@pytest.mark.parametrize("message,fact", [
    ("怎么去？", "31 分钟"), ("有接驳吗", "不依赖接驳"), ("我几点面试", "10:00"),
    ("天气如何", "7℃"), ("酒店能报销吗", "主办方"), ("午餐吃什么", "园区食堂"),
    ("预算是多少", "390 元"), ("在哪家公司面试", "示例科技"),
])
def test_local_context(client, message, fact):
    result = chat(client, message)
    assert result["source"] == "local" and fact in result["reply"]


def enable_mock(app, database):
    app.state.settings = Settings(database=database, llm_api_base="https://example.invalid/v1/",
                                  llm_api_key="offline-test-only", llm_model="")


def test_live_prompt_full_context_memory_history_and_redaction(app, client, mock_http, database):
    enable_mock(app, database)
    client.post(MEMORY, json={"content": "早餐不吃辣", "weight": 9})
    context = {**PLAN, "nested": [{"details": ["行程尾部", 22, True, None]}]}
    sent = []

    def handler(request):
        assert str(request.url) == "https://example.invalid/v1/chat/completions"
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "请留意换乘。" * 45}}]})

    mock_http(handler)
    history = [{"role": "user", "content": "我叫王小明，手机13800138000。"}, {"role": "assistant", "content": "你好"}]
    answer = chat(client, "我习惯坐地铁，微信号wxid_aaaa。改成周日吧", context, history=history)
    assert answer["source"] == "llm" and answer["suggest_replan"]
    assert len(answer["reply"]) == 200
    assert len(sent) == 1 and sent[0]["model"] == "qwen3.8-flash"
    messages = sent[0]["messages"]
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    assert all(pii not in str(messages) for pii in ("王小明", "13800138000", "wxid_aaaa"))
    payload = json.loads(messages[-1]["content"])
    assert payload["plan_context"] == context
    assert payload["preferences"] == answer["used_memories"] == ["早餐不吃辣", "习惯地铁"]
    assert "改成周日" in payload["message"]
    disabled = chat(client, "怎么去？", use_live_llm=False)
    assert disabled["source"] == "local" and len(sent) == 1


def test_private_fields_masked_in_nested_context_and_reply(app, client, mock_http, database):
    enable_mock(app, database)

    def handler(request):
        messages = json.loads(request.content)["messages"]
        context = json.loads(messages[-1]["content"])["plan_context"]
        assert context["passenger"] == {"real_name": "＊＊", "phone": "＊＊", "wechat_id": "＊＊"}
        assert context["route"] == [{"name": "南京站"}]
        return httpx.Response(200, json={"choices": [{"message": {"content": "请核实电话13800138000"}}]})

    mock_http(handler)
    answer = chat(client, "确认一下", {"route": [{"name": "南京站"}],
                                     "passenger": {"real_name": "赵一", "phone": 13800138000, "wechat_id": "xyz123"}})
    assert answer["source"] == "llm" and "13800138000" not in answer["reply"]


@pytest.mark.parametrize("failure", ["timeout", "status", "invalid", "empty"])
def test_llm_fallback(app, client, database, mock_http, failure):
    enable_mock(app, database)

    def handler(request):
        if failure == "timeout":
            raise httpx.ReadTimeout("simulated")
        if failure == "status":
            return httpx.Response(503, text="private provider diagnostics")
        if failure == "invalid":
            return httpx.Response(200, json={"choices": []})
        return httpx.Response(200, json={"choices": [{"message": {"content": "  "}}]})

    mock_http(handler)
    result = chat(client, "从车站怎么去？我预算有限")
    assert result["source"] == "local" and "南京南站" in result["reply"]
    assert result["used_memories"] == ["预算敏感"]


def test_input_validation(client):
    for value in ("", "  ", "问" * 801):
        assert client.post(CHAT, json={"message": value, "plan_context": {}}).status_code == 422
    assert client.post(CHAT, json={"message": "你好"}).status_code == 422
    for data in ({"content": "短"}, {"content": "长"*121}, {"content": "喜欢地铁", "weight": 3.9}):
        assert client.post(MEMORY, json=data).status_code == 422
    assert client.post(BUDGET, json={"days": -1}).status_code == 422
    assert client.get(MEMORY).json()["items"] == []
