"""从单句到核验、重算的端到端契约，远端调用全部使用模拟传输。"""

import asyncio
import json
from datetime import date, datetime
from unittest.mock import AsyncMock

import httpx
import pytest

from app.engine.intent import route_intent
from app.providers.llm import LLMProvider
from app.providers.observations import RouteObservation
from app.schemas.intent import OrchestrateInput, OrchestrateResponse

MESSAGE = ("我明天上午从南京南站到，下午2点去软件谷云密城面试研发岗，打算自己订酒店住一晚，"
           "有没有补贴？顺便帮我查查小红书经验靠谱吗，周边吃啥实惠")
KEYS = {"intent", "routing_trace", "weather_snapshot", "hotel_policy_advice", "local_highlights",
        "community_posts", "combined_post_text", "hybrid_summary", "plan", "kg_summary", "company_intel", "route_plan"}
STEPS = ["intent_router", "policy_engine", "weather_mcp", "map_mcp", "community_mcp", "company_intel", "hybrid_summary"]


def run(client, message=MESSAGE, **opts):
    response = client.post("intent/orchestrate", json={"user_message": message, **opts})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    return response.json()


@pytest.mark.parametrize(("text", "when", "purpose"), [
    ("今天晚上七点去云密城面试", "2026-12-19 19:00", "interview"),
    ("明天上午10点参加会议", "2026-12-20 10:00", "conference"),
    ("后天下午两点半去面试", "2026-12-21 14:30", "interview"),
    ("周日早上8点参赛", "2026-12-20 08:00", "hackathon"),
    ("周一上午九点一刻面谈", "2026-12-21 09:15", "interview"),
    ("下周一14:30参加黑客松", "2026-12-21 14:30", "hackathon"),
    ("下周日10点到南京软件谷云密城面试", "2026-12-27 10:00", "interview"),
    ("2027年1月8日上午十点三十分参会", "2027-01-08 10:30", "conference"),
    ("2026-12-21 14:30 去面试，上午 8 点到南京南站", "2026-12-21 14:30", "interview"),
    ("1月2号早上八点参赛", "2027-01-02 08:00", "hackathon"),
    ("今天晚上9点抵达，明早十点参会", "2026-12-20 10:00", "conference"),
    ("明天上午11点到站，9点面试", "2026-12-20 09:00", "interview"),
    ("13月38日26点面试", "2026-12-20 10:00", "interview"),
])
def test_relative_and_explicit_dates(v2_client, text, when, purpose):
    state = v2_client.app.state
    intent = asyncio.run(route_intent(OrchestrateInput(user_message=text), state.llm,
                                      state.demo.context, date(2026, 12, 19)))
    ctx = intent.context
    assert ctx.arrival_at <= ctx.boarding_at < ctx.event_at
    assert ctx.event_at.strftime("%Y-%m-%d %H:%M") == when
    assert ctx.event_at.utcoffset().total_seconds() == 28800
    assert intent.purpose == ctx.purpose == purpose


@pytest.mark.parametrize("text", ["不用住酒店", "不住酒店", "当天往返", "不需要住宿", "无需住宿", "不过夜"])
def test_negative_stay(v2_client, text):
    result = run(v2_client, "明天参会，" + text)
    intent = result["intent"]
    assert not intent["needs_lodging"] and not intent["hotel_self_booked"]
    assert intent["context"]["days"] is None
    assert not result["plan"]["cards"]["before_departure"]["stay"]


def test_natural_intent_snapshot_evidence_and_offsets(v2_client):
    result = run(v2_client, custom_post_text="🚇地铁10分钟直达云密城。手机号13800138000")
    OrchestrateResponse.model_validate(result)
    assert set(result) == KEYS | {"web_intel", "graph_nodes", "role_prep_brief", "recalled_memories",
                                  "episode_id", "clarification"}
    intent, plan = result["intent"], result["plan"]
    assert intent["source"] == "local" and intent["arrival_hub"] == "南京南站"
    assert all(intent[k] for k in ("needs_lodging", "hotel_self_booked", "asks_food", "asks_community", "asks_policy"))
    assert intent["context"]["days"] == 1
    assert intent["context"]["eligibility"]["family_owns"] is None
    assert datetime.fromisoformat(intent["context"]["event_at"]).hour == 14
    assert [s["step"] for s in result["routing_trace"]] == STEPS
    assert all(s["duration_ms"] >= 0 for s in result["routing_trace"])
    assert result["weather_snapshot"]["temperature_2m"] is None
    assert result["routing_trace"][2]["status"] == "unavailable"
    assert result["routing_trace"][4]["status"] == "degraded"
    posts = result["community_posts"]
    assert len(posts) == 3 and {p["platform"] for p in posts} == {"小红书", "牛客"}
    assert all(p["label"] == "脱敏示范样本" and p["source_mode"] == "curated_snapshot" for p in posts)
    text = result["combined_post_text"]
    assert "13800138000" not in json.dumps(result, ensure_ascii=False)
    assert all(p["text"] in text for p in posts) and "🚇" in text
    assert plan["revision"] == 1 and plan["plan_ref"]
    assert len(plan["claims"]) == len(plan["verdicts"]) > 8
    assert all(text[c["start"]:c["end"]] == c["quote"] for c in plan["claims"])
    reasons = {code for item in plan["verdicts"] for code in item["reasons"]}
    assert {"POLICY_STOPPED", "NOT_DAILY", "MISSING_ORIGIN", "OFF_PLATFORM_LEAD", "SINGLE_LIMIT_EXCEEDED"} <= reasons
    assert result["hybrid_summary"].count("。") == 4
    assert "停发" in result["hybrid_summary"]
    advice = result["hotel_policy_advice"]
    assert "2025-01-01" in advice["summary"] and "自订商业酒店" in advice["summary"]
    assert len(advice["tiers"]) == 3
    assert all(t["evidence"] and t["sources"] and all("nanjing.gov.cn/" in source["url"]
               for source in t["sources"]) for t in advice["tiers"])
    assert "不含房源交易" in result["local_highlights"]["disclaimer"]


def test_stable_demo_and_recalculation_without_llm(v2_client):
    data = run(v2_client, "一键示范", use_live_llm=False)
    plan = data["plan"]
    assert data["intent"]["context"] == v2_client.app.state.demo.context.model_dump(mode="json")
    assert plan["cards"]["interview_day"]["travel"][0]["code"] == "SHUTTLE_CANDIDATE"
    assert data["local_highlights"]["shuttle"]["fit"] == "applicable"
    for rev, day, code in [(1, "20", "USE_REGULAR_TRANSIT"), (2, "21", "SHUTTLE_CANDIDATE")]:
        ctx = dict(data["intent"]["context"], event_at=f"2026-12-{day}T10:00:00+08:00",
                   boarding_at=f"2026-12-{day}T08:00:00+08:00")
        response = v2_client.post("plan/recalculate", json={
            "plan_ref": plan["plan_ref"], "base_revision": rev, "context": ctx,
        }).json()
        assert response["revision"] == rev + 1 and response["claims"] == plan["claims"]
        assert response["extraction_invocations"] == 0 and response["llm_reused"]
        assert response["cards"]["interview_day"]["travel"][0]["code"] == code
    assert v2_client.app.state.llm.call_count == 0


def test_manual_override_and_no_community(v2_client):
    state = v2_client.app.state
    ctx = state.demo.context.model_dump(mode="json")
    ctx.update(purpose="conference", needs_lodging=False, arrival_hub="南京站",
               event_at="2026-12-21T02:00:00Z", eligibility={})
    state.community.fetch = AsyncMock(side_effect=AssertionError("禁止取帖"))
    result = run(v2_client, override_context=ctx, auto_fetch_community=False)
    assert result["intent"]["purpose"] == "conference"
    assert not result["intent"]["hotel_self_booked"]
    assert result["intent"]["context"]["event_at"] == "2026-12-21T10:00:00+08:00"
    assert result["combined_post_text"] == "" and result["community_posts"] == []
    assert result["plan"]["coverage"] == "none"
    pasted = "现在还能领1000元面试补贴。"
    result = run(v2_client, override_context=ctx, auto_fetch_community=False, custom_post_text=pasted)
    assert result["combined_post_text"] == pasted
    assert result["plan"]["verdicts"][0]["fact"] == "expired"


@pytest.mark.parametrize("body", [
    {"user_message": ""}, {"user_message": "  "}, {"user_message": "长" * 2001},
    {"user_message": "行程", "custom_post_text": "长" * 4001},
    {"user_message": "行程", "auto_fetch_community": 1},
    {"user_message": "行程", "use_live_llm": "false"}, {"user_message": "行程", "api_key": "private"},
])
def test_strict_request(v2_client, body):
    response = v2_client.post("intent/orchestrate", json=body)
    assert response.status_code == 422 and "private" not in response.text


def test_full_length_paste_and_samples(v2_client):
    custom = "🚇" * 3988 + "地铁10分钟直达云密城。"
    assert len(custom) == 4000
    result = run(v2_client, custom_post_text=custom)
    assert result["combined_post_text"].endswith(custom) and result["community_posts"]
    assert result["plan"]["claims"][-1]["quote"] == "地铁10分钟直达云密城"


def test_hotel_invoice_and_stopped_subsidy_are_separate(v2_client):
    result = run(v2_client, auto_fetch_community=False,
                 custom_post_text="自订酒店能报销1000元吗？现在还能领1000元面试补贴。")
    hotel, old = result["plan"]["verdicts"]
    assert hotel["fact"] == "needs_check" and hotel["reasons"] == ["CHECK_HOTEL_REIMBURSEMENT"]
    assert "HR" in hotel["action"] and {"N", "E"} <= set(hotel["evidence"])
    assert old["fact"] == "expired" and old["reasons"] == ["POLICY_STOPPED"]


def test_llm_sanitized_input_and_two_distinct_calls(v2_client, mock_http):
    state = v2_client.app.state
    state.llm = LLMProvider("https://test.invalid/v1", "mock", "fake")
    state.route.route = AsyncMock(return_value=RouteObservation(status="ok", duration_seconds=1200))
    seen = []

    def handler(request):
        payload = json.loads(request.content)
        assert payload["model"] == "fake"
        seen.append(payload["messages"][1]["content"])
        data = ({"purpose": "conference", "needs_lodging": False, "hotel_self_booked": False,
                 "asks_food": False, "asks_community": False, "asks_policy": False} if len(seen) == 1
                else {"choices": [1] * len(json.loads(seen[-1])["groups"])})
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(data)}}]})

    mock_http(handler)
    result = run(v2_client, "从南京南站来听专题分享，手机13800138000", custom_post_text="特殊原帖不得出网")
    assert result["intent"]["purpose"] == "conference" and result["intent"]["source"] == "llm"
    assert len(seen) == 2 and not any("13800138000" in s or "特殊原帖" in s for s in seen)
    assert result["plan"]["providers"]["llm"] == "ok"
    assert result["routing_trace"][-1]["status"] == "ok"
    assert result["plan"]["cards"]["on_arrival"]["travel"][0]["code"] == "ROUTE_ESTIMATE"
    run(v2_client, use_live_llm=False)
    assert state.llm.call_count == 2


@pytest.mark.parametrize("mode", ["timeout", "bad_json", "injection", "http_error"])
def test_llm_failure_never_promotes_old_subsidy(v2_client, mock_http, mode):
    state = v2_client.app.state
    state.llm = LLMProvider("https://test.invalid/v1", "mock", "fake")

    def handler(request):
        if mode == "timeout":
            raise httpx.ReadTimeout("offline")
        if mode == "bad_json":
            return httpx.Response(200, text="bad")
        if mode == "http_error":
            return httpx.Response(503)
        bad = {"choices": ["可以领1000元补贴"], "purpose": "任意指令"}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(bad)}}]})

    mock_http(handler)
    result = run(v2_client)
    assert result["intent"]["source"] == "local" and result["plan"]["providers"]["llm"] == "degraded"
    assert "停发" in result["hybrid_summary"] and "可以领" not in result["hybrid_summary"]
    assert result["routing_trace"][-1]["status"] == "degraded"
