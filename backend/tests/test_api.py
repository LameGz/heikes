"""完整 HTTP 契约验收。所有资格、帖子、外部观察值都是本地构造的测试数据。"""

import asyncio
import json
import logging
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import perf_counter
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.providers.llm import LLMProvider
from app.providers.observations import RouteObservation, WeatherObservation
from app.schemas.cards import PlanResponse

BASE = "http://testserver/api/v1/"
SUBMISSION = {
    "venue": "yunmicheng", "observed_on": "2026-12-19",
    "text": "云密城北门访客要先登记，请预留时间。", "consent": True,
}


def offline(**changes):
    args = dict(database=":memory:", rate_limit=300, llm_api_base="", llm_api_key="",
                llm_model="", amap_api_key="")
    return Settings(**(args | changes))


@pytest.fixture
def client():
    with TestClient(create_app(offline()), base_url=BASE) as c:
        yield c


@pytest.fixture
def demo(demo_data):
    fixture = demo_data["fixtures"][0]
    return {k: fixture[k] for k in ("context", "raw_post_text", "source", "allow_remote_extract")}


def verify(client, demo):
    response = client.post("plan/verify-and-build", json=demo)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    PlanResponse.model_validate(response.json())
    return response.json()


def post_recalc(client, plan, context):
    return client.post("plan/recalculate", json={
        "plan_ref": plan["plan_ref"], "base_revision": plan["revision"], "context": context,
    })


def post_enrich(client, plan, context, features=("route", "weather")):
    return client.post("plan/enrich", json={
        "plan_ref": plan["plan_ref"], "revision": plan["revision"],
        "context": context, "features": features,
    })


def assert_error(response, status, code):
    assert response.status_code == status
    assert response.headers["Cache-Control"] == "no-store"
    assert set(response.json()) == {"error"}
    error = response.json()["error"]
    assert set(error) == {"code", "message", "fields", "retryable"}
    assert error["code"] == code
    assert error["retryable"] == (status in (429, 503))


def sql(client, statement, params=()):
    # 使用应用生命周期内的同一事件循环和 SQLite 连接。
    def run():
        db = client.app.state.db
        with db:
            return [dict(row) for row in db.execute(statement, params)]
    return client.portal.call(run)


def submit(client, **fields):
    return client.post("experiences/submit", json=SUBMISSION | fields)


def travel(plan):
    return [card["code"] for card in plan["cards"]["interview_day"]["travel"]]


def test_E01_receipt_and_owner(client):
    response = submit(client)
    assert response.status_code == 201
    receipt = response.json()
    assert receipt == {"submission_id": receipt["submission_id"], "status": "pending_review",
                       "publicly_visible": False}
    assert client.get("experiences").json()["my_submissions"] == [receipt]
    assert sql(client, "SELECT owner_session FROM experience")[0]["owner_session"] == client.cookies["fm_sid"]
    client.cookies.clear()
    assert client.get("experiences").json() == {"items": [], "my_submissions": []}


@pytest.mark.parametrize("bad", [{"status": "verified"}, {"consent": False}, {"consent": 1},
                                {"owner_session": "spoofed"}, {"text": "     "}])
def test_E02_refuse_state_and_missing_consent(client, bad):
    assert_error(submit(client, **bad), 422, "INVALID_EXPERIENCE")
    assert not sql(client, "SELECT * FROM experience")


def test_E03_pending_and_rejected_invisible(client):
    submit(client)
    assert not client.get("experiences?venue=yunmicheng").json()["items"]
    sql(client, """UPDATE experience SET status='rejected', reviewed_at='2026-12-20',
                   review_basis='未能核实'""")
    listing = client.get("experiences").json()
    assert not listing["items"]
    assert listing["my_submissions"][0]["status"] == "rejected"
    assert not listing["my_submissions"][0]["publicly_visible"]


def test_E04_moderated_view_and_paging(client):
    receipt = submit(client).json()
    submit(client, venue="nanjing_south", observed_on="2026-12-18")
    with pytest.raises(sqlite3.IntegrityError):
        sql(client, "UPDATE experience SET status='verified'")
    sql(client, """UPDATE experience SET status='verified', reviewed_at='2026-12-19T20:00:00+08:00',
                   review_basis='已到现场查证'""")
    listing = client.get("experiences?venue=yunmicheng").json()
    assert len(listing["items"]) == 1
    public = listing["items"][0]
    assert public["id"] == receipt["submission_id"] and public["safe_text"] == SUBMISSION["text"]
    assert "owner_session" not in public and "review_basis" not in public
    assert all(item["publicly_visible"] for item in listing["my_submissions"])
    assert client.get("experiences?limit=1&offset=1").json()["items"][0]["venue"] == "nanjing_south"


@pytest.mark.parametrize("contact,secret", [
    pytest.param("联系电话 13800138000", "13800138000", id="E05"),
    pytest.param("微信号：visitor_12345", "visitor_12345", id="E06"),
    ("手机 １３８００１３８０００", "１３８００１３８０００"),
    ("VX:alpha_0007", "alpha_0007"),
])
def test_redaction_before_sqlite(client, contact, secret):
    response = submit(client, text=SUBMISSION["text"] + contact)
    assert response.status_code == 201 and secret not in response.text
    row = sql(client, "SELECT * FROM experience")[0]
    assert row["pii_redacted"] == 1 and row["pii_checked"] == 1
    assert secret not in str(row) and SUBMISSION["text"] in row["safe_text"]


@pytest.mark.parametrize("text", ["加我微信visitor_12345直接安排", "加我VX免审核", "电话13800138000"])
def test_E07_pure_lead_not_stored(client, text):
    response = submit(client, text=text)
    assert_error(response, 422, "PII_DETECTED")
    assert text not in response.text and "visitor_12345" not in response.text
    assert sql(client, "SELECT count(*) AS count FROM experience")[0]["count"] == 0


def test_E08_scene_rights_and_station(client):
    empty = client.get("venue/yunmicheng/scenes").json()
    assert empty["scenes"] == [] and empty["scene_status"] == "not_collected"
    assert empty["south_station"]["evidence"] == ["S"]
    assert "行李寄存" in str(empty["south_station"]["items"])
    insert = """INSERT INTO scene VALUES (?, 'yunmicheng','入口',?,
                '2026-12-20T09:00:00+08:00','项目组',?,?,?)"""
    published = "2026-12-20T10:00:00+08:00"
    for rights, privacy in [(1, 0), (0, 1)]:
        with pytest.raises(sqlite3.IntegrityError):
            sql(client, insert, ("bad", "bad.jpg", rights, privacy, published))
    sql(client, insert, ("draft", "private.jpg", 1, 1, None))
    sql(client, insert, ("ok", "entrance.jpg", 1, 1, published))
    result = client.get("venue/yunmicheng/scenes").json()
    assert result["scene_status"] == "collected"
    assert [item["id"] for item in result["scenes"]] == ["ok"]


def test_E09_weather_timeout_and_separate_route(client, demo):
    plan = verify(client, demo)
    state = client.app.state
    state.weather.forecast = AsyncMock(side_effect=httpx.ReadTimeout("simulated"))
    state.route.route = AsyncMock(return_value=RouteObservation("ok", 1800))
    result = post_enrich(client, plan, demo["context"]).json()
    assert result["status"] == "partial"
    assert result["providers"]["weather"] == "unavailable"
    assert result["providers"]["route"] == "ok"
    wear = result["cards"]["interview_day"]["wear"][0]["detail"]
    assert "整洁上衣" in wear and "℃" not in wear
    assert "30 分钟" in result["cards"]["on_arrival"]["travel"][0]["detail"]
    # 个人路线可估算，但不能修补帖子中两条缺少起点的断言。
    assert all(item["reasons"] == ["MISSING_ORIGIN"] for item in result["verdicts"][4:6])


def test_E10_weather_range_and_feature_selection(client, demo):
    plan = verify(client, demo)
    state = client.app.state
    state.route.route = AsyncMock()
    state.weather.forecast = AsyncMock(return_value=WeatherObservation(
        "unavailable", reason="FORECAST_OUT_OF_RANGE"))
    result = post_enrich(client, plan, demo["context"], ["weather"]).json()
    assert "FORECAST_OUT_OF_RANGE" == result["cards"]["interview_day"]["wear"][0]["code"]
    assert "℃" not in str(result["cards"])
    state.route.route.assert_not_called()


def test_E11_recalculate_reuses_claims_and_pinned_rules(client, demo, monkeypatch):
    state = client.app.state
    state.llm = LLMProvider("https://mock.invalid/v1", "stub", "stub")
    state.llm.extract = AsyncMock(side_effect=TimeoutError())
    plan = verify(client, demo | {"allow_remote_extract": True})
    assert state.llm.extract.await_count == 1
    next_catalog = state.catalogs.get_active_catalog().model_copy(deep=True, update={"version": "nj-next"})
    next(r for r in next_catalog.rules if r.id == "AI").data.windows = [("12:00", "13:00")]
    client.portal.call(state.catalogs.import_catalog, next_catalog)
    assert client.get("policies/nanjing").json()["version"] == "nj-next"
    assert client.get("policies/nanjing?version=nj-20261219.1").json()["version"] == plan["ruleset_version"]
    forbidden = AsyncMock(side_effect=AssertionError("unexpected external call"))
    monkeypatch.setattr(httpx.AsyncClient, "send", forbidden)
    monkeypatch.setattr("app.api.plan.extract_claims", forbidden)
    state.weather.forecast = state.route.route = forbidden
    result = post_recalc(client, plan, demo["context"]).json()
    assert result["llm_reused"] and result["extraction_invocations"] == 0
    assert state.llm.extract.await_count == 1
    forbidden.assert_not_called()
    assert result["revision"] == 2 and result["claims"] == plan["claims"]
    assert result["ruleset_version"] == plan["ruleset_version"]
    assert result["refresh_required"] == ["route", "weather"]
    assert travel(result) == ["SHUTTLE_CANDIDATE"]


def test_E12_no_shuttle_after_sunday_recalc_or_enrich(client, demo):
    plan = verify(client, demo)
    assert travel(plan) == ["SHUTTLE_CANDIDATE"]
    sunday = demo["context"] | {"boarding_at": "2026-12-20T12:00:00+08:00",
                                "event_at": "2026-12-20T14:00:00+08:00"}
    result = post_recalc(client, plan, sunday).json()
    assert travel(result) == ["USE_REGULAR_TRANSIT"]
    assert "SHUTTLE_CANDIDATE" not in str(result)
    assert result["verdicts"][6]["reasons"] == ["NON_WORKDAY", "OFF_PEAK"]
    client.app.state.route.route = AsyncMock(return_value=RouteObservation("ok", 1800))
    enriched = post_enrich(client, result, sunday).json()
    assert travel(enriched) == ["USE_REGULAR_TRANSIT"]
    assert enriched["revision"] == result["revision"]
    assert travel(post_recalc(client, result, demo["context"]).json()) == ["SHUTTLE_CANDIDATE"]


def test_E13_conflict_and_context_binding(client, demo):
    plan = verify(client, demo)
    ctx = demo["context"]
    assert_error(post_enrich(client, plan, ctx | {"boarding_at": None}), 409, "REVISION_CONFLICT")
    assert post_recalc(client, plan, ctx).status_code == 200
    assert_error(post_recalc(client, plan, ctx), 409, "REVISION_CONFLICT")
    assert_error(post_enrich(client, plan, ctx), 409, "REVISION_CONFLICT")


def test_E14_ttl_no_extension_on_recalc(client, demo):
    store = client.app.state.plans
    store.clock = lambda: 100
    plan = verify(client, demo)
    store.clock = lambda: 1899
    result = post_recalc(client, plan, demo["context"]).json()
    store.clock = lambda: 1900
    assert_error(post_recalc(client, result, demo["context"]), 410, "PLAN_EXPIRED")
    assert_error(post_enrich(client, result, demo["context"]), 410, "PLAN_EXPIRED")
    client.cookies.clear()
    assert_error(post_enrich(client, result, demo["context"]), 404, "PLAN_NOT_FOUND")


def test_E15_no_post_and_first_visit(client, demo):
    ctx = demo["context"]
    plan = verify(client, {"context": ctx})
    assert plan["claims"] == plan["verdicts"] == [] and plan["coverage"] == "none"
    assert plan["extraction_invocations"] == 0 and plan["revision"] == 1
    assert set(plan["cards"]) == {"before_departure", "on_arrival", "interview_day"}
    for stage in plan["cards"].values():
        assert set(stage) == {"stay", "travel", "wear", "avoid"}
    assert plan["cards"]["on_arrival"]["stay"][0]["code"] == "SOUTH_STATION_GUIDE"
    assert "首次到访" in plan["cards"]["interview_day"]["avoid"][0]["detail"]
    ctx["eligibility"]["first_visit"] = False
    new_plan = post_recalc(client, plan, ctx).json()
    assert "首次到访" not in new_plan["cards"]["interview_day"]["avoid"][0]["detail"]
    assert plan["cards"]["before_departure"]["stay"] == new_plan["cards"]["before_departure"]["stay"]


def test_E16_recalculate_p95(demo):
    """计时覆盖请求体读取、FastAPI 校验、中间件、重算和响应序列化。"""
    samples = []
    app = create_app(offline())

    async def timed(scope, receive, send):
        start = perf_counter()
        await app(scope, receive, send)
        if scope.get("path") == "/api/v1/plan/recalculate":
            samples.append((perf_counter() - start) * 1000)

    with TestClient(timed, base_url=BASE) as client:
        plan = verify(client, demo)
        assert len(plan["claims"]) == 9
        for i in range(105):
            context = demo["context"] | {"boarding_at": f"2026-12-{20 + i % 2}T08:00:00+08:00"}
            result = post_recalc(client, plan, context)
            assert result.status_code == 200
            plan = result.json()
            assert plan["revision"] == i + 2 and plan["extraction_invocations"] == 0
    measured = sorted(samples[5:])
    assert len(measured) == 100
    print(f"E16 ASGI warmup=5 n=100 p50_ms={measured[49]:.3f} "
          f"p95_ms={measured[94]:.3f} max_ms={measured[-1]:.3f}")
    assert measured[94] <= 200


def test_E17_discard_late_enrichment(client, demo):
    plan = verify(client, demo)
    ctx = demo["context"]
    started, release = Event(), Event()

    async def delayed(day):
        started.set()
        await asyncio.to_thread(release.wait, 3)
        return WeatherObservation("ok", air_temperature=20)

    client.app.state.weather.forecast = delayed
    with ThreadPoolExecutor(1) as pool:
        late = pool.submit(post_enrich, client, plan, ctx, ["weather"])
        try:
            assert started.wait(2)
            current = post_recalc(client, plan, ctx | {"boarding_at": None}).json()
            assert travel(current) == ["USE_REGULAR_TRANSIT"]
        finally:
            release.set()
        assert_error(late.result(timeout=5), 409, "REVISION_CONFLICT")


def test_E19_combined_offline_fallback(client, demo):
    state = client.app.state
    state.llm = LLMProvider("https://mock.invalid/v1", "stub", "stub")
    state.llm.extract = AsyncMock(side_effect=httpx.ConnectError("offline"))
    state.route.route = AsyncMock(side_effect=TimeoutError())
    state.weather.forecast = AsyncMock(side_effect=TimeoutError())
    plan = verify(client, demo | {"allow_remote_extract": True})
    result = post_enrich(client, plan, demo["context"]).json()
    assert result["providers"] == {"llm": "degraded", "weather": "unavailable", "route": "unavailable"}
    assert result["status"] == "partial" and len(result["claims"]) == 9
    assert result["verdicts"][3]["fact"] == "expired"
    assert result["verdicts"][1]["ad"] == "off_platform_lead"
    assert result["cards"]["interview_day"]["wear"]
    health = client.get("health").json()
    assert health["providers"] == result["providers"]
    state.weather.forecast.assert_awaited_once()
    state.route.route.assert_awaited_once()


def test_E20_remote_body_logs_and_database(client, demo, caplog, monkeypatch):
    caplog.set_level(logging.DEBUG)
    payloads = []
    phone, handle = "13800138000", "visitor_nj123"
    raw = f"🚇地铁10分钟直达云密城。加我微信{handle}。电话{phone}"
    original = httpx.AsyncClient

    def respond(request):
        payloads.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "not json"}}]})

    monkeypatch.setattr(httpx, "AsyncClient",
                        lambda **kw: original(transport=httpx.MockTransport(respond), **kw))
    client.app.state.llm = LLMProvider("https://mock.invalid/v1", "stub", "stub")
    result = verify(client, demo | {"raw_post_text": raw, "allow_remote_extract": True})
    assert result["extraction_invocations"] == len(payloads) == 2
    assert result["providers"]["llm"] == "degraded"
    posted = payloads[0]["messages"][1]["content"]
    assert len(posted) == len(raw) and "＊" in posted
    assert "eligibility" not in posted and "南京南站" not in posted
    dump = client.portal.call(lambda: "\n".join(client.app.state.db.iterdump()))
    assert "地铁10分钟直达云密城" not in dump
    for secret in (phone, handle, raw):
        assert secret not in str(payloads) + dump + caplog.text + str(result)


@pytest.mark.parametrize("case,code", [
    ("length", "POST_TOO_LONG"), ("timeline", "INVALID_TIMELINE"),
    ("extra", "INVALID_CONTEXT"), ("invalid-json", "INVALID_CONTEXT"),
    ("contact", "PII_DETECTED"), ("experience-extra", "INVALID_EXPERIENCE"),
])
def test_E21_no_echo(client, demo, case, code):
    secret = "原文隐私13800138000微信visitor_nj123"
    body = demo | {"raw_post_text": secret}
    if case == "contact":
        response = submit(client, text="加我微信visitor_nj123")
    elif case == "experience-extra":
        response = submit(client, text=secret, **{secret: secret})
    elif case == "invalid-json":
        response = client.post("plan/verify-and-build", content=("{" + secret).encode(),
                               headers={"Content-Type": "application/json"})
    else:
        if case == "length":
            body["raw_post_text"] += "🚇" * 4001
        elif case == "extra":
            body[secret] = secret
        elif case == "timeline":
            body["context"]["event_at"] = body["context"]["boarding_at"]
        response = client.post("plan/verify-and-build", json=body)
    assert_error(response, 422, code)
    for value in ("input", "原文隐私", "13800138000", "visitor_nj123"):
        assert value not in response.text


def test_E22_session_and_cookie(client, demo):
    response = client.get("health")
    cookie = response.headers["set-cookie"]
    assert re.search("fm_sid=[a-f0-9]{64};", cookie)
    assert "HttpOnly" in cookie and "Path=/" in cookie and "samesite=lax" in cookie.lower()
    assert "Secure" not in cookie
    plan = verify(client, demo)
    client.cookies.clear()
    assert_error(post_recalc(client, plan, demo["context"]), 404, "PLAN_NOT_FOUND")
    assert_error(post_enrich(client, plan, demo["context"]), 404, "PLAN_NOT_FOUND")
    with TestClient(create_app(offline()), base_url=BASE.replace("http:", "https:")) as secure:
        assert "Secure" in secure.get("health").headers["set-cookie"]


def test_E23_rate_limited():
    with TestClient(create_app(offline(rate_limit=1)), base_url=BASE) as c:
        assert c.get("health").status_code == 200
        c.cookies.clear()
        assert_error(c.get("health"), 429, "RATE_LIMITED")


def test_lru_access_order(demo):
    with TestClient(create_app(offline(max_sessions=2)), base_url=BASE) as c:
        first, second = verify(c, demo), verify(c, demo)
        first = post_recalc(c, first, demo["context"]).json()
        third = verify(c, demo)
        assert_error(post_recalc(c, second, demo["context"]), 404, "PLAN_NOT_FOUND")
        assert post_recalc(c, first, demo["context"]).status_code == 200
        assert post_recalc(c, third, demo["context"]).status_code == 200


def test_demo_catalog_health_and_cors(client, demo_data, catalog):
    for origin in ("http://localhost:5173", "http://127.0.0.1:5173"):
        response = client.options("plan/recalculate", headers={
            "Origin": origin, "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type",
        })
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == origin
        assert response.headers["access-control-allow-credentials"] == "true"
    assert "access-control-allow-origin" not in client.get("health", headers={"Origin": "http://invalid"}).headers
    assert client.get("demo/fixture").json() == demo_data["fixtures"][0]
    assert client.get("policies/nanjing").json() == catalog.model_dump(mode="json")
    assert_error(client.get("policies/nanjing?version=unknown"), 404, "CATALOG_NOT_FOUND")
    assert set(client.get("health").json()["providers"].values()) == {"not_requested"}
    sql(client, "UPDATE catalog SET active=0")
    assert_error(client.get("health"), 503, "CATALOG_UNAVAILABLE")


def test_restart_preserves_pending_and_drops_plans(demo):
    with TemporaryDirectory(dir=Path(__file__).resolve().parents[1]) as directory:
        settings = offline(database=Path(directory) / "restart.db")
        with TestClient(create_app(settings), base_url=BASE) as first:
            receipt = submit(first).json()
            plan = verify(first, demo)
            sid = first.cookies["fm_sid"]
        with TestClient(create_app(settings), base_url=BASE) as second:
            second.cookies.set("fm_sid", sid)
            assert second.get("experiences").json()["my_submissions"] == [receipt]
            assert_error(post_recalc(second, plan, demo["context"]), 404, "PLAN_NOT_FOUND")


@pytest.mark.parametrize("settings,code", [
    (offline(database=Path(__file__).parent), "DATABASE_UNAVAILABLE"),
    (offline(catalog_path=Path(__file__).parent / "absent.json"), "CATALOG_UNAVAILABLE"),
])
def test_core_unavailable(settings, code):
    with TestClient(create_app(settings), base_url=BASE) as c:
        assert_error(c.get("health"), 503, code)
