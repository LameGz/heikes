"""v4.0 离线验收。通过 HTTP MockTransport 校验真实请求，数据库使用独立会话。"""

import asyncio
import json
import logging
import secrets
from datetime import date, datetime
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.engine import visit_graph
from app.engine.rules import SHANGHAI
from app.main import create_app
from app.providers import tinyfish, weather
from app.providers.llm import LLMProvider
from app.providers.tinyfish import TinyFishSearchProvider
from app.providers.weather import WeatherProvider, event_observation
from app.schemas.intent import OrchestrateResponse

TRIP = datetime(2026, 12, 21, 10, 30, tzinfo=SHANGHAI)
SEARCH = "https://search.invalid"
PHONE = "13800138000"


def visit(client, text, **kwargs):
    response = client.post("intent/orchestrate", json={"user_message": text, **kwargs})
    assert response.status_code == 200
    return OrchestrateResponse.model_validate(response.json())


def _post(url, title="华为面试", snippet="准备项目复盘"):
    return dict(position=1, url=url, title=title, site_name="社区", snippet=snippet)


def test_tinyfish_two_concurrent_queries_ttl_pii_and_limit(v2_client, mock_http, monkeypatch, caplog):
    token = secrets.token_urlsafe(24)
    caplog.set_level(logging.DEBUG)
    now = [0]
    monkeypatch.setattr(tinyfish, "monotonic", lambda: now[0])
    intent = visit(v2_client, "华为后端面试").intent
    intent.target_company = "华为 " + PHONE
    requests = []
    both = asyncio.Event()

    async def handler(request):
        assert request.method == "GET" and request.url.host == "search.invalid"
        assert request.headers["X-API-Key"] == token and "authorization" not in request.headers
        assert list(request.url.params) == ["query"]
        assert request.extensions["timeout"]["read"] == 6
        query = request.url.params["query"]
        requests.append(query)
        if len(requests) == 2:
            both.set()
        await asyncio.wait_for(both.wait(), timeout=1)
        assert PHONE not in query
        name = "role" if "面试经验" in query else "guide"
        data = [_post("https://www.nowcoder.com/discuss/one?ref=test", "后端面经" + PHONE, "微信 abcdefg"),
                _post("https://www.nowcoder.com/discuss/one#more"), _post("javascript:x"), {},
                _post("https://www.nowcoder.com/" + PHONE)]
        title = "南京接驳" if name == "guide" else "华为面试"
        data.extend(_post(f"https://www.nowcoder.com/{name}/{i}", title) for i in range(10))
        return httpx.Response(200, json={"results": data})

    mock_http(handler)
    provider = TinyFishSearchProvider(SEARCH, token)
    results = asyncio.run(provider.search(intent))
    assert len(results) == len({r.url for r in results}) == 8
    assert {r.category for r in results} == {"company_role", "community_guide"}
    assert all(r.source == "tinyfish_live" for r in results)
    assert all(value not in str(results) + caplog.text for value in (PHONE, token, "abcdefg"))
    assert results[0].url == "https://www.nowcoder.com/discuss/one"
    assert any("后端 面试经验 牛客 小红书" in q for q in requests)
    assert "南京软件谷 云密城 天隆寺 住宿 吃饭 接驳 避坑" in requests
    now[0] = 599
    assert asyncio.run(provider.search(intent)) == results and len(requests) == 2
    now[0] = 601
    asyncio.run(provider.search(intent))
    assert len(requests) == 4


def test_tinyfish_partial_failure_recovery_and_offline(v2_client, mock_http):
    assert not Settings().tinyfish_api_key
    intent = visit(v2_client, "面试研发岗").intent
    assert asyncio.run(TinyFishSearchProvider().search(intent)) == []
    calls = []

    def handler(request):
        query = request.url.params["query"]
        calls.append(query)
        if "面试经验" in query:
            assert "南京软件谷 云密城 研发" in query
            raise httpx.ReadTimeout("offline")
        return httpx.Response(200, json={"results": [_post("https://example.org/guide", "天隆寺换乘")]})

    mock_http(handler)
    provider = TinyFishSearchProvider(SEARCH, secrets.token_hex())
    assert [r.category for r in asyncio.run(provider.search(intent))] == ["community_guide"]
    assert len(asyncio.run(provider.search(intent))) == 1 and len(calls) == 3
    mock_http(lambda request: httpx.Response(503))
    assert asyncio.run(TinyFishSearchProvider(SEARCH, secrets.token_hex()).search(intent)) == []


def test_masked_web_context_and_official_policy_stay_separate(v2_client, mock_http):
    state = v2_client.app.state
    state.tinyfish = TinyFishSearchProvider(SEARCH, secrets.token_hex())
    state.llm = LLMProvider("https://model.invalid", secrets.token_hex(), "demo")
    messages = []

    def handler(request):
        if request.method == "GET":
            if "面试经验" in request.url.params["query"]:
                rows = [_post("https://www.nowcoder.com/discuss/1", snippet="准备项目复盘 " + PHONE),
                        _post("https://nowcoder.com.invalid/post", snippet="冒牌站点不进模型")]
            else:
                rows = [_post("https://www.xiaohongshu.com/explore/abc", snippet="园区门口等候 接驳")]
            return httpx.Response(200, json={"results": rows})
        content = json.loads(request.content)["messages"][1]["content"]
        messages.append(content)
        data = ({"purpose": "interview", "needs_lodging": False, "hotel_self_booked": False,
                 "asks_food": False, "asks_community": True, "asks_policy": True} if len(messages) == 1
                else {"choices": [0] * len(json.loads(content)["groups"])})
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(data)}}]})

    mock_http(handler)
    output = visit(v2_client, "去华为面试算法岗，补贴还有吗？手机" + PHONE, custom_post_text="私密原帖，能领1000元面试补贴。")
    assert output.intent.source == "llm" and output.intent.target_role == "算法"
    assert "停发" in output.hybrid_summary and "准备项目复盘" not in output.combined_post_text
    assert all(word in messages[-1] for word in ("牛客", "准备项目复盘", "小红书", "园区门口等候", "未核实"))
    assert not any(s in str(messages) for s in ("私密原帖", PHONE, "冒牌站点不进模型"))
    assert any(s.url.endswith("/discuss/1") for s in output.company_intel.sources)
    assert any("nanjing.gov.cn" in s.url for s in output.company_intel.sources)
    assert output.plan.providers.llm == "ok"


def _meteo():
    return {
        "current": {"time": "2026-12-19T14:15", "temperature_2m": 4, "apparent_temperature": 3,
                    "precipitation_probability": 5, "weather_code": 3},
        "hourly": {"time": ["2026-12-21T10:00", "2026-12-30T10:00"],
                   "temperature_2m": [11, 17], "apparent_temperature": [10, 15],
                   "precipitation_probability": [5, 95], "weather_code": [0, 61]},
    }


def test_weather_retry_cache_new_event_and_expiry(mock_http, monkeypatch):
    calls = []
    now = [0]
    monkeypatch.setattr(weather, "monotonic", lambda: now[0])

    def handler(request):
        assert request.url.params["forecast_days"] == "14"
        assert request.extensions["timeout"]["read"] == 6
        calls.append(request.url.host)
        if len(calls) == 1:
            raise httpx.ReadTimeout("simulated")
        return httpx.Response(200, json=_meteo())

    mock_http(handler)
    provider = WeatherProvider("", open_meteo_enabled=True)
    assert asyncio.run(provider.snapshot(TRIP)).event.temperature_2m == 11
    now[0] = 899
    with monkeypatch.context() as cached:
        cached.setattr(weather, "_hourly_points", lambda _: pytest.fail("缓存命中不应重新解析 14 天数据"))
        assert asyncio.run(provider.snapshot(TRIP.replace(day=30))).event.temperature_2m == 17
    assert calls == ["api.open-meteo.com"] * 2
    now[0] = 901
    assert asyncio.run(provider.snapshot(TRIP)).status == "ok" and len(calls) == 3


@pytest.mark.parametrize("failure", ["timeout", "http", "malformed"])
def test_weather_wttr_when_meteo_fails(mock_http, failure):
    calls = []

    def handler(request):
        calls.append(request.url.host)
        if len(calls) <= 2:
            if failure == "timeout":
                raise httpx.ReadTimeout("simulated")
            return httpx.Response(502 if failure == "http" else 200, json={})
        assert str(request.url) == "https://wttr.in/Nanjing?format=j1"
        assert request.extensions["timeout"]["read"] == 5
        return httpx.Response(200, json={
            "current_condition": [{"temp_C": "8", "FeelsLikeC": "6", "weatherCode": "296",
                                   "localObsDateTime": "2026-12-19 02:00 PM", "precipMM": "1.5"}],
            "weather": [{"date": "2026-12-19", "hourly": [{"time": "0", "chanceofrain": "2"},
                                                          {"time": "1200", "chanceofrain": "60"}]}],
        })

    mock_http(handler)
    result = asyncio.run(WeatherProvider("", open_meteo_enabled=True).snapshot(TRIP))
    assert calls == ["api.open-meteo.com", "api.open-meteo.com", "wttr.in"]
    assert (result.source, result.status, result.description) == ("wttr", "ok", "小雨")
    assert (result.temperature_2m, result.apparent_temperature, result.precipitation_probability) == (8, 6, 60)
    assert result.event is None and event_observation(result).air_temperature is None


def test_current_weather_out_of_range_is_healthy(v2_client, mock_http):
    mock_http(lambda request: httpx.Response(200, json=_meteo()))
    v2_client.app.state.weather = WeatherProvider("", open_meteo_enabled=True)
    result = visit(v2_client, "2027年2月5日去面试")
    snapshot = result.weather_snapshot
    assert snapshot.temperature_2m == 4 and snapshot.event is None
    assert snapshot.status == result.plan.providers.weather == result.routing_trace[2].status == "ok"
    assert result.plan.cards.interview_day.wear[0].code == "FORECAST_OUT_OF_RANGE"
    assert "4℃" not in result.hybrid_summary
    assert "4℃" not in result.plan.cards.interview_day.wear[0].detail


@pytest.mark.parametrize("role", ["算法", "研发", "后端", "前端", "测试", "产品", "Java", "C++", "大模型", "笔试"])
def test_explicit_role_is_not_a_company(v2_client, role):
    result = visit(v2_client, "明天去云密城面试" + role + "岗")
    assert result.intent.target_role == role and result.intent.target_company is None
    assert "tinyfish_search_node" in result.graph_nodes and "company_intel_node" in result.graph_nodes


def test_company_name_is_not_role(v2_client):
    result = visit(v2_client, "去中兴通讯南京研发中心面试")
    assert result.intent.target_company == "中兴通讯南京研发中心" and result.intent.target_role is None


@pytest.mark.parametrize("local", [False, True])
def test_actual_conditional_graph_and_memory_barrier(v2_client, monkeypatch, local):
    if local:
        monkeypatch.setattr(visit_graph, "_GRAPH", None)
    state = v2_client.app.state
    state.tinyfish.search = AsyncMock(return_value=[])
    result = visit(v2_client, "今天到南京南站，去华为面试后端，手机" + PHONE, custom_post_text="绝不能存的原帖")
    assert result.graph_nodes == [
        "intent_router_node", "memory_recall", "weather_node", "policy_node", "map_route_node", "company_intel_node",
        "tinyfish_search_node", "community_verify_node", "kg_context_node", "hybrid_summary_node",
        "memory_episode_node",
    ]
    assert result.web_intel == [] and result.intent.target_role == "后端"
    rows = v2_client.portal.call(lambda: [dict(row) for row in state.db.execute("SELECT * FROM visit_episode")])
    assert len(rows) == 1 and rows[0]["target_role"] == "后端" and rows[0]["target_company"] == "华为"
    assert rows[0]["estimated_budget"] > 0 and rows[0]["arrival_hub"] == "南京南站"
    assert PHONE not in str(rows) and "绝不能存的原帖" not in str(rows)
    conference = visit(v2_client, "明天去云密城参加大模型大会")
    assert conference.intent.target_role is None
    assert "company_intel_node" not in conference.graph_nodes
    assert "tinyfish_search_node" not in conference.graph_nodes
    manual = visit(v2_client, "华为算法面试", auto_fetch_community=False)
    assert "tinyfish_search_node" not in manual.graph_nodes
    state.tinyfish.search.assert_awaited_once()
    assert v2_client.portal.call(lambda: state.db.execute("SELECT count(*) FROM visit_episode").fetchone()[0]) == 3


@pytest.mark.parametrize(("text", "purpose", "word"), [
    ("去云密城参加考试", "exam", "考场"),
    ("参加黑客松，想看接驳攻略", "hackathon", "参赛"),
    ("参加会议，想了解住宿", "conference", "参会"),
])
def test_guides_match_event_without_interview_noise(v2_client, mock_http, text, purpose, word):
    queries = []

    def handler(request):
        queries.append(request.url.params["query"])
        return httpx.Response(200, json={"results": [_post("https://example.org/guide", "南京软件谷活动攻略")]})

    mock_http(handler)
    v2_client.app.state.tinyfish = TinyFishSearchProvider(SEARCH, secrets.token_hex())
    result = visit(v2_client, text)
    assert result.intent.purpose == purpose
    assert "company_intel_node" not in result.graph_nodes
    assert result.web_intel[0].category == "community_guide"
    assert len(queries) == 1 and word in queries[0] and "面试" not in queries[0]


def _month(offset):
    today = datetime.now(SHANGHAI).date()
    year, month = divmod(today.year * 12 + today.month - 1 + offset, 12)
    return date(year, month + 1, 1).isoformat()


def test_multimonth_timeline_rank_budget_window_and_isolation(v2_client):
    client = v2_client
    for content, weight in [("偏好地铁", 4), ("预算敏感", 9)]:
        assert client.post("memory/preferences", json={"content": content, "weight": weight}).status_code == 201
    rows = [
        (-12, "interview", "窗口外公司", "算法", 1234),
        (-2, "interview", "华为", "算法", 300),
        (-1, "exam", None, "笔试", 100),
        (0, "interview", "中兴", "Java", 200),
        (0, "conference", "中兴", None, 60),
        (1, "conference", "未来公司", None, 900),
    ]
    for offset, purpose, company, role, amount in rows:
        response = client.post("memory/episodes", json={
            "event_date": _month(offset), "purpose": purpose, "target_company": company,
            "target_role": role, "estimated_budget": amount,
        })
        assert response.status_code == 201 and "owner_session" not in response.json()
        assert response.json()["month_key"] == _month(offset)[:7]
    timeline = client.get("memory/timeline-summary?months=12").json()
    assert timeline["months_covered"] == 3 and timeline["total_visits"] == 4
    assert timeline["top_preferences"] == ["预算敏感", "偏好地铁"]
    assert len(set(timeline["next_month_advice"])) == 3
    recaps = timeline["monthly_recaps"]
    assert [r["month"] for r in recaps] == [_month(i)[:7] for i in (0, -1, -2)]
    assert [r["total_budget"] for r in recaps] == [260, 100, 300]
    assert all(r["highlight"] for r in recaps)
    assert recaps[0]["companies"] == ["中兴"] and recaps[0]["roles"] == ["Java"]
    assert set(recaps[0]["purposes"]) == {"interview", "conference"}
    assert all(s in timeline["overall_summary"] for s in ("华为", "中兴", "算法", "660", "预算敏感"))
    assert "窗口外公司" not in str(timeline) and "未来公司" not in str(timeline)
    assert client.get("memory/timeline-summary?months=1").json()["total_visits"] == 2
    client.cookies.clear()
    empty = client.get("memory/timeline-summary").json()
    assert empty["total_visits"] == empty["months_covered"] == 0
    assert empty["monthly_recaps"] == empty["top_preferences"] == []
    assert len(empty["next_month_advice"]) == 3


def test_episode_input_privacy_and_validation(v2_client):
    data = {"event_date": _month(0), "target_company": "手机" + PHONE,
            "target_role": "微信 abcdefgh", "arrival_hub": "test@example.com"}
    receipt = v2_client.post("memory/episodes", json=data)
    assert receipt.status_code == 201
    assert all(receipt.json()[k] is None for k in ("target_company", "target_role", "arrival_hub"))
    for extra in ({"estimated_budget": -1}, {"purpose": "invalid"}, {"owner_session": "fake"},
                  {"summary_note": "不能存的任意帖子"}, {"event_date": "2026-13-32"}):
        assert v2_client.post("memory/episodes", json=data | extra).status_code == 422
    for months in [0, 13]:
        assert v2_client.get(f"memory/timeline-summary?months={months}").status_code == 422
    assert v2_client.get("memory/timeline-summary").json()["total_visits"] == 1


def test_disk_persistence_for_same_cookie_after_reopen(tmp_path):
    settings = Settings(database=tmp_path / "episode.db")
    base = "http://testserver/api/v1/"
    with TestClient(create_app(settings), base_url=base) as client:
        visit(client, "今天下午去华为面试Java岗")
        cookie = client.cookies["fm_sid"]
    with TestClient(create_app(settings), base_url=base, cookies={"fm_sid": cookie}) as client:
        recap = client.get("memory/timeline-summary").json()
        assert recap["total_visits"] == 1
        assert recap["monthly_recaps"][0]["roles"] == ["Java"]
