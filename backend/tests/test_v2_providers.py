"""供应商契约测试。用模拟 HTTP 走真实 SDK，覆盖 JSON 和 SSE 两种 MCP 返回。"""

import asyncio
import json
import logging
import os
from datetime import datetime
from unittest.mock import AsyncMock

import httpx
import httpx2
import pytest
from mcp.client import streamable_http

from app.config import PROVIDER_KEYS, Settings, load_env
from app.engine.rules import SHANGHAI
from app.providers.community import CommunityProvider
from app.providers.weather import FIELDS, WeatherProvider

EVENT = datetime(2026, 12, 21, 10, 30, tzinfo=SHANGHAI)


def test_env_priority_quotes_comments_and_offline_default(tmp_path, monkeypatch):
    assert not Settings().open_meteo_enabled and not Settings().llm_api_key
    assert not Settings().xhs_mcp_url and not Settings().nowcoder_mcp_url
    for key in PROVIDER_KEYS:
        monkeypatch.setenv(key, "")
        monkeypatch.delenv(key)
    monkeypatch.delenv("FUMIAN_OFFLINE")
    monkeypatch.setenv("LLM_MODEL", "system-model")
    path = tmp_path / "provider.env"
    path.write_text(
        "\ufeff# 配置\nexport LLM_API_BASE='https://test.invalid/v1'\nLLM_MODEL=file-model\n"
        'LLM_API_KEY = "test#value" # 注释\nAMAP_API_KEY=mock-amap   # 注释\n'
        "XHS_MCP_URL=http://localhost:18060/mcp\nNOWCODER_MCP_URL=http://localhost:3000/mcp\n"
        "UNRELATED_TEST_IGNORED=no\nFUMIAN_OPEN_METEO=0\n", encoding="utf-8")
    load_env(path)
    settings = Settings()
    assert settings.llm_model == "system-model" and settings.llm_api_base == "https://test.invalid/v1"
    assert settings.llm_api_key == "test#value" and settings.amap_api_key == "mock-amap"
    assert settings.xhs_mcp_url.endswith("18060/mcp") and settings.nowcoder_mcp_url.endswith("3000/mcp")
    assert not settings.open_meteo_enabled and "UNRELATED_TEST_IGNORED" not in os.environ
    assert "test#value" not in repr(settings) and "mock-amap" not in repr(settings)


def _weather():
    return {
        "current": {"time": "2026-12-19T14:15", "temperature_2m": 2, "apparent_temperature": -2,
                    "precipitation_probability": 5, "weather_code": 3},
        "hourly": {"time": ["2026-12-21T09:00", "2026-12-21T10:00"],
                   "temperature_2m": [10, 16], "apparent_temperature": [8, 18],
                   "precipitation_probability": [2, 90], "weather_code": [0, 61]},
    }


def test_meteo_current_and_hourly_are_distinct(v2_client, mock_http):
    def handler(request):
        assert request.url.host == "api.open-meteo.com"
        params = request.url.params
        assert params["latitude"] == "31.98" and params["longitude"] == "118.76"
        assert params["current"] == params["hourly"] == ",".join(FIELDS)
        assert params["timezone"] == "Asia/Shanghai"
        assert request.extensions["timeout"]["read"] == 6
        return httpx.Response(200, json=_weather())

    mock_http(handler)
    state = v2_client.app.state
    state.weather = WeatherProvider("", open_meteo_enabled=True)
    result = v2_client.post("intent/orchestrate", json={"user_message": "一键示范"}).json()
    snapshot, plan = result["weather_snapshot"], result["plan"]
    assert snapshot["temperature_2m"] == 2 and snapshot["apparent_temperature"] == -2
    assert snapshot["source"] == "open_meteo" and snapshot["status"] == "ok"
    assert snapshot["event"]["apparent_temperature"] == 18
    assert snapshot["event"]["precipitation_probability"] == 90
    assert snapshot["event"]["weather_code"] == 61 and snapshot["event"]["description"] == "雨"
    assert snapshot["hourly"][0]["time"].endswith("+08:00")
    wear = plan["cards"]["interview_day"]["wear"][0]["detail"]
    assert "18℃" in wear and "伞" in wear and "-2℃" not in wear
    forecast = asyncio.run(state.weather.forecast(EVENT))
    assert forecast.air_temperature == 16
    later = asyncio.run(state.weather.forecast(EVENT.replace(day=25)))
    assert later.reason == "FORECAST_OUT_OF_RANGE" and later.air_temperature is None
    exported = v2_client.post("plan/push", json={"channel": "markdown_preview", "plan_ref": plan["plan_ref"]}).json()
    assert "18℃" in exported["markdown_card"]
    route_only = v2_client.post("plan/enrich", json={
        "plan_ref": plan["plan_ref"], "revision": 1, "context": result["intent"]["context"],
        "features": ["route"],
    })
    assert route_only.status_code == 200
    exported = v2_client.post("plan/push", json={"channel": "markdown_preview", "plan_ref": plan["plan_ref"]}).json()
    assert "18℃" in exported["markdown_card"]


@pytest.mark.parametrize("case", ["timeout", "error", "bad_response", "bad_reading"])
def test_meteo_unavailable_is_not_zero(case, mock_http, v2_client):
    def handler(request):
        if case == "timeout":
            raise httpx.ReadTimeout("offline")
        if case == "error":
            return httpx.Response(502)
        if case == "bad_response":
            return httpx.Response(200, text="html")
        data = _weather()
        data["current"]["precipitation_probability"] = 101
        return httpx.Response(200, json=data)

    mock_http(handler)
    v2_client.app.state.weather = WeatherProvider("", open_meteo_enabled=True)
    result = v2_client.post("intent/orchestrate", json={"user_message": "一键示范"}).json()
    assert result["routing_trace"][2]["status"] == "unavailable"
    assert result["weather_snapshot"]["temperature_2m"] is None
    assert result["plan"]["providers"]["weather"] == "unavailable"


def test_mcp_sdk_both_sources_and_redaction(v2_client, monkeypatch, caplog):
    seen = []
    caplog.set_level(logging.DEBUG)

    def handler(request):
        if request.method != "POST":
            return httpx2.Response(405)
        rpc = json.loads(request.content)
        method = rpc["method"]
        if method.startswith("notifications/"):
            return httpx2.Response(202)
        if method == "initialize":
            result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                      "serverInfo": {"name": "mock", "version": "1"}}
        elif method == "tools/list":
            result = {"tools": [{"name": name, "inputSchema": {"type": "object"}}
                               for name in ("search_feeds", "get_feed_detail", "nowcoder_search")]}
        elif method == "tools/call":
            params = rpc["params"]
            seen.append((params["name"], params["arguments"]))
            if params["name"] == "search_feeds":
                data = {"feeds": [{"id": "feed9", "xsecToken": "private-token",
                                   "noteCard": {"displayTitle": "南京云密城面试"}}]}
            elif params["name"] == "get_feed_detail":
                data = {"data": {"note": {"desc": "地铁10分钟直达云密城。电话13800138000 https://fake.invalid"}}}
            else:
                data = {"items": [{"title": "南京软件谷", "summary": "现在还能领1000元面试补贴。",
                                   "url": "https://www.nowcoder.com/discuss/999", "author": "不应输出的名字"}]}
            result = {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}]}
        else:
            return httpx2.Response(404)
        message = {"id": rpc["id"], "jsonrpc": "2.0", "result": result}
        if method == "tools/call" and request.url.host == "nc.invalid":
            return httpx2.Response(200, headers={"Content-Type": "text/event-stream"},
                                   text="event: message\ndata: " + json.dumps(message) + "\n\n")
        return httpx2.Response(200, json=message)

    monkeypatch.setattr(streamable_http, "create_mcp_http_client",
                        lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(handler)))
    v2_client.app.state.community = CommunityProvider("https://xhs.invalid/mcp", "https://nc.invalid/mcp")
    response = v2_client.post("intent/orchestrate", json={
        "user_message": "南京云密城面试，隐私输入，查查牛客与小红书",
    })
    data = response.json()
    assert {n for n, _ in seen} == {"search_feeds", "get_feed_detail", "nowcoder_search"}
    assert all("隐私输入" not in str(arguments) for _, arguments in seen)
    assert dict(seen)["nowcoder_search"]["response_format"] == "json"
    assert dict(seen)["get_feed_detail"]["feed_id"] == "feed9"
    assert {p["id"] for p in data["community_posts"]} == {"xhs-feed9", "nc-999"}
    assert all(p["source_mode"] == "xhs_mcp_live" for p in data["community_posts"])
    assert data["routing_trace"][4]["status"] == "ok"
    assert data["plan"]["verdicts"][-1]["fact"] == "expired"
    for secret in ("private-token", "13800138000", "fake.invalid", "不应输出的名字"):
        assert secret not in response.text and secret not in caplog.text


def test_partial_or_failed_sources(v2_client):
    provider = v2_client.app.state.community = CommunityProvider("https://x.invalid", "https://n.invalid")
    xhs, nowcoder = provider.adapters
    xhs.search = AsyncMock(side_effect=TimeoutError())
    post = nowcoder._post("南京面试", "云密城访客入口要登记。", "post-1")
    nowcoder.search = AsyncMock(return_value=[post, post])
    result = v2_client.post("intent/orchestrate", json={"user_message": "明天面试"}).json()
    assert len(result["community_posts"]) == 3
    assert result["community_posts"][0]["platform"] == "牛客"
    assert result["community_posts"][0]["source_mode"] == "xhs_mcp_live"
    assert result["routing_trace"][4]["status"] == "degraded"
    nowcoder.search = AsyncMock(side_effect=RuntimeError("unavailable"))
    result = v2_client.post("intent/orchestrate", json={"user_message": "明天参赛"}).json()
    assert all(p["source_mode"] == "curated_snapshot" for p in result["community_posts"])
    assert "黑客松" in result["community_posts"][0]["title"]
