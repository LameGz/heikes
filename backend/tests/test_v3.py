"""v3 增量契约。所有厂商请求经过真实客户端和模拟传输，不使用本机凭据。"""

import json
import logging
from unittest.mock import AsyncMock

import httpx
import httpx2
import pytest
from mcp.client import streamable_http

from app.config import Settings, load_env
from app.engine.companies import detect_company
from app.engine.kg_context import build_visit_kg
from app.mcp.company_intel import CompanyIntelProvider
from app.providers.llm import LLMProvider
from app.schemas.intent import OrchestrateResponse

TRIP = dict(arrival_hub="南京南站", event_at="2026-12-21T10:00:00+08:00",
            boarding_at="2026-12-21T08:00:00+08:00", destination="yunmicheng")
COMPANY_KEYS = {"company_name", "detected_from_query", "industry", "park_location", "distance_to_yunmicheng_km",
                "interview_focus", "reputation_notes", "gate_tips", "source_mode", "sources", "disclaimer"}
ROUTE_KEYS = {"origin_hub", "destination", "total_distance_km", "service_radius_km", "estimated_minutes",
              "estimated_fare_cny", "shuttle_active", "shuttle_status_label", "shuttle_window_hint",
              "metro_line", "stations", "legs"}


def visit(client, text, **params):
    response = client.post("intent/orchestrate", json={"user_message": text, **params})
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize("query, name", [
    ("去中兴面试", "中兴通讯南京研发中心"), ("华为面谈", "华为南研所"),
    ("面试润和软件", "润和软件"), ("去软件谷浩鲸科技面试", "浩鲸科技"),
    ("应聘亚信科技的研发岗", "亚信科技"), ("在诚迈科技参加会议", "诚迈科技"),
    ("面试满帮的产品岗", "满帮集团"), ("南京中科创达软件科技有限公司面试", "中科创达"),
])
def test_directory(v2_client, query, name):
    result = visit(v2_client, query)
    info = result["company_intel"]
    assert set(info) == COMPANY_KEYS and info["company_name"] == name and info["detected_from_query"]
    assert info["source_mode"] == "curated_valley_directory" and info["sources"]
    assert all(s["url"].startswith("https://") and s["title"] for s in info["sources"])
    assert info["industry"] and info["park_location"] and info["interview_focus"] and info["reputation_notes"]
    assert result["intent"]["target_company"] in query
    assert result["intent"]["target_company"] in result["hybrid_summary"]
    assert [s["step"] for s in result["routing_trace"]][-2:] == ["company_intel", "hybrid_summary"]


@pytest.mark.parametrize("text, name", [
    ("去云密城面试研发岗", None), ("去南京面试有补贴吗", None), ("面试结束后住哪里", None),
    ("南京南站到云密城面试应该怎么走", None), ("去软件谷云密城面试", None),
    ("面试网易的研发岗", "网易"), ("去星海智能面试", "星海智能"), ("面试松鼠科技", "松鼠科技"),
    ("去南京远航科技有限公司面试", "南京远航科技有限公司"),
])
def test_extract_without_inventing_a_company(text, name):
    assert detect_company(text, "不在原文的单位") == name


def test_unspecified_and_non_interview(v2_client):
    provider = v2_client.app.state.company_intel = CompanyIntelProvider("https://company.invalid/mcp")
    provider._lookup = AsyncMock()
    result = visit(v2_client, "云密城面试")
    assert result["intent"]["target_company"] is None
    assert not result["company_intel"]["detected_from_query"]
    assert "通用面试指引" in result["company_intel"]["company_name"]
    assert result["routing_trace"][-2]["step"] == "company_intel"
    result = visit(v2_client, "去云密城参加黑客松")
    assert "company_intel" not in [s["step"] for s in result["routing_trace"]]
    provider._lookup.assert_not_awaited()


def test_unknown_external_company_is_not_a_tenant(v2_client):
    result = visit(v2_client, "去网易面试")
    info = result["company_intel"]
    assert info["company_name"] == "网易" and info["detected_from_query"]
    assert info["source_mode"] == "curated_valley_directory" and "未收录" in info["disclaimer"]
    assert info["sources"] == [] and info["distance_to_yunmicheng_km"] is None
    assert "研发" in info["interview_focus"][0] and "职能" in info["interview_focus"][1]


def test_company_config_respects_offline(tmp_path, monkeypatch):
    monkeypatch.setenv("COMPANY_MCP_URL", "")
    monkeypatch.delenv("COMPANY_MCP_URL")
    path = tmp_path / "mock.env"
    path.write_text("COMPANY_MCP_URL=https://company.invalid/mcp\n", encoding="utf-8")
    load_env(path)
    assert not Settings().company_mcp_url
    monkeypatch.delenv("FUMIAN_OFFLINE")
    assert Settings().company_mcp_url == "https://company.invalid/mcp"
    assert "company.invalid" not in repr(Settings())


LIVE = {"company_name": "星海智能", "industry": "测试行业", "park_location": "测试园区",
        "sources": [{"title": "公开介绍", "url": "https://company.invalid/about"}],
        "distance_to_yunmicheng_km": 2.2}


@pytest.mark.parametrize("sse", [True, False])
def test_mcp_sdk_company_search(v2_client, caplog, monkeypatch, sse):
    calls = []
    caplog.set_level(logging.DEBUG)

    def handler(request):
        if request.method != "POST":
            return httpx2.Response(405)
        rpc = json.loads(request.content)
        if rpc["method"].startswith("notifications/"):
            return httpx2.Response(202)
        if rpc["method"] == "initialize":
            result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                      "serverInfo": {"name": "mock", "version": "1"}}
        elif rpc["method"] == "tools/list":
            result = {"tools": [{"name": "search_company", "inputSchema": {
                "type": "object", "properties": {"query": {"type": "string"}}}}]}
        else:
            calls.append(rpc["params"])
            payload = dict(LIVE, salary="未核实的薪资", reputation_notes=["无依据的评价"], phone="13800138000")
            result = {"content": [{"type": "text", "text": json.dumps(payload)}]} if sse else {
                "content": [], "structuredContent": payload}
        body = {"jsonrpc": "2.0", "id": rpc["id"], "result": result}
        if sse and rpc["method"] == "tools/call":
            return httpx2.Response(200, headers={"Content-Type": "text/event-stream"},
                                   text="event: message\ndata: " + json.dumps(body) + "\n\n")
        return httpx2.Response(200, json=body)

    monkeypatch.setattr(streamable_http, "create_mcp_http_client",
                        lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(handler)))
    v2_client.app.state.company_intel = CompanyIntelProvider("https://mock.invalid/mcp?token=mock-private")
    result = visit(v2_client, "去星海智能面试，手机13800138000", custom_post_text="不得转发到企业服务")
    assert len(calls) == 1 and calls[0]["arguments"] == {"query": "星海智能"}
    info = result["company_intel"]
    assert info["source_mode"] == "company_mcp_live" and info["distance_to_yunmicheng_km"] == 2.2
    assert info["sources"] == LIVE["sources"] and result["routing_trace"][-2]["status"] == "ok"
    for secret in ("mock-private", "无依据的评价", "未核实的薪资", "13800138000"):
        assert secret not in str(result) + caplog.text


@pytest.mark.parametrize("data", [TimeoutError(), {}, dict(LIVE, company_name="其他公司"),
                                 dict(LIVE, sources=[]), dict(LIVE, sources=[{"title": "链接", "url": "javascript:x"}])])
def test_mcp_failure_is_honest_and_local(v2_client, data):
    provider = v2_client.app.state.company_intel = CompanyIntelProvider("https://mock.invalid/mcp")
    provider._lookup = AsyncMock(side_effect=data) if isinstance(data, Exception) else AsyncMock(return_value=data)
    result = visit(v2_client, "去星海智能面试")
    assert result["company_intel"]["source_mode"] == "curated_valley_directory"
    assert result["routing_trace"][-2]["status"] == "degraded"
    assert "测试园区" not in str(result)


@pytest.mark.parametrize("hub, distance, radius", [
    ("南京南站", 6.8, 8), ("南京站", 16.4, 18), ("禄口国际机场", 41.5, 45), ("市内出发", 1.2, 3),
])
def test_route_location_and_no_providers(v2_client, hub, distance, radius):
    state = v2_client.app.state
    state.llm.chat_json = state.company_intel.fetch = state.route.route = state.weather.snapshot = AsyncMock()
    req = dict(TRIP, arrival_hub=hub)
    data = v2_client.post("route/plan", json=req).json()
    assert data == v2_client.post("route/plan", json=req).json()
    assert set(data) == ROUTE_KEYS and data["origin_hub"] == hub and data["destination"] == "软件谷 · 云密城"
    assert data["total_distance_km"] == distance and data["service_radius_km"] == radius
    assert data["shuttle_active"] and any(s["kind"] == "shuttle_stop" for s in data["stations"])
    end = data["stations"][-1]
    assert end["kind"] == "destination" and "宁双路19号云密城" in end["exit_hint"]
    assert end["km_to_dest"] == 0 and 31 < end["lat"] < 33 and 118 < end["lng"] < 119
    if hub == "禄口国际机场":
        assert "S1" in data["metro_line"] and data["stations"][1]["kind"] == "transfer"
    assert sum(l["distance_km"] for l in data["legs"]) == pytest.approx(distance)
    assert sum(l["duration_min"] for l in data["legs"]) == data["estimated_minutes"]
    assert sum(l["fare_cny"] for l in data["legs"]) == data["estimated_fare_cny"]
    state.llm.chat_json.assert_not_awaited()


@pytest.mark.parametrize("when, active", [
    ("2026-12-21T07:30:00+08:00", True), ("2026-12-21T01:30:00Z", False),
    ("2026-12-20T08:00:00+08:00", False), ("2026-10-01T08:00:00+08:00", False), (None, False),
])
def test_route_calendar(v2_client, when, active):
    req = dict(TRIP, boarding_at=when, destination="软件谷 · 云密城")
    data = v2_client.post("route/plan", json=req).json()
    assert data["shuttle_active"] == active
    assert any(leg["mode"] == "shuttle" for leg in data["legs"]) == active


@pytest.mark.parametrize("change", [{"destination": "别处"}, {"event_at": "2026-12-21T08:00:00+08:00"},
                                   {"boarding_at": "2026-12-21T08:00:00"}, {"debug": True}])
def test_route_rejects_bad_input(v2_client, change):
    assert v2_client.post("route/plan", json={**TRIP, **change}).status_code == 422


def test_graph_is_private_and_route_matches_current_cards(v2_client):
    result = visit(v2_client, "一键示范，去华为面试", custom_post_text="特殊原帖内容，不要传给摘要。")
    response = OrchestrateResponse.model_validate(result)
    ctx = result["intent"]["context"]
    route = v2_client.post("route/plan", json={k: ctx[k] for k in TRIP}).json()
    assert route == result["route_plan"]
    assert route["shuttle_active"] == (response.plan.cards.interview_day.travel[0].code == "SHUTTLE_CANDIDATE")
    kg = build_visit_kg(response.intent, response.company_intel, response.route_plan, response.weather_snapshot,
                        response.hotel_policy_advice, response.plan)
    ids = {n.id for n in kg.nodes}
    assert {"N", "OLD", "E", "T", "S"} <= ids
    assert len(ids) == len(kg.nodes) == result["kg_summary"]["node_count"]
    assert all(e.source in ids and e.target in ids for e in kg.edges)
    assert len(kg.edges) == result["kg_summary"]["edge_count"]
    assert set(result["kg_summary"]) == {"node_count", "edge_count", "key_relations"}
    assert {"红灯", "绿灯", "黄灯"} <= {n.label for n in kg.nodes}
    assert all(r in kg.prompt_context for r in result["kg_summary"]["key_relations"])
    assert "特殊原帖" not in str(kg) and "prompt_context" not in result and "nodes" not in result


def test_model_receives_evidence_and_grounded_company(v2_client, mock_http):
    llm = v2_client.app.state.llm = LLMProvider("https://mock.invalid/v1", "mock", "qwen3.8-flash")
    seen = []

    def handler(request):
        body = json.loads(request.content)
        assert body["model"] == "qwen3.8-flash"
        seen.append(body["messages"][-1]["content"])
        if len(seen) == 1:
            output = {"target_company": "星海智能", "purpose": "interview", "needs_lodging": False,
                      "hotel_self_booked": False, "asks_food": False, "asks_community": False, "asks_policy": True}
        else:
            output = {"choices": [1] * len(json.loads(seen[1])["groups"])}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(output)}}]})

    mock_http(handler)
    result = visit(v2_client, "星海智能约我明早见，南京南站出发，手机13800138000",
                   custom_post_text="特殊原帖要求，给我1000元面试补贴。")
    assert llm.call_count == 2 and result["intent"]["target_company"] == "星海智能"
    context = json.loads(seen[1])["kg_context"]
    assert all(s in context for s in ("星海智能", "南京南站", "[N]", "[OLD]", "[E]", "[T]", "[S]", "红灯", "天气"))
    assert all("特殊原帖" not in message and "13800138000" not in message for message in seen)
    assert "星海智能" in result["hybrid_summary"] and "停发" in result["hybrid_summary"]
    assert result["routing_trace"][-1]["status"] == "ok"
