"""仅向 MockTransport 投递，验证日历、匿名会话、渠道回执及评判入库。"""

import json
import logging
import re
import sqlite3

import httpx
import pytest

from app.db import DEFAULT_MIGRATION_PATH, initialize_database

URLS = {
    "feishu": "https://open.feishu.cn/open-apis/bot/v2/hook/offline-mock",
    "wecom": "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=offline-mock",
}
RATING = {"venue": "yunmicheng", "target_type": "post", "target_id": "sample-xhs-stay",
          "vote": "helpful", "consent": True}


@pytest.fixture
def ref(v2_client):
    return v2_client.post("intent/orchestrate", json={"user_message": "一键示范"}).json()["plan"]["plan_ref"]


def push(client, ref, channel="markdown_preview", url=None):
    return client.post("plan/push", json={"plan_ref": ref, "channel": channel, "webhook_url": url})


def test_preview_ics_folding_and_latest_revision(v2_client, ref):
    response = push(v2_client, ref)
    data = response.json()
    assert response.status_code == 200 and data["delivered"] is False
    assert set(data) == {"channel", "message", "delivered", "markdown_card", "ics_content"}
    assert all(word in data["markdown_card"] for word in ["云密城", "天隆寺", "接驳", "2025-01-01"])
    calendar = data["ics_content"]
    assert calendar.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n")
    assert calendar.endswith("END:VEVENT\r\nEND:VCALENDAR\r\n")
    assert "DTSTART:20261221T020000Z" in calendar and "DURATION:PT1H" in calendar
    assert re.search(r"DTSTAMP:\d{8}T\d{6}Z\r\n", calendar)
    assert "SEQUENCE:0" in calendar and "BEGIN:VEVENT" in calendar
    assert all(len(s.encode("utf-8")) <= 75 for s in calendar.split("\r\n"))
    assert "\r\n " in calendar and "\n" not in calendar.replace("\r\n", "")
    uid = re.search(r"UID:([^\r]+)", calendar)[1]
    assert ref not in response.text and v2_client.cookies["fm_sid"] not in response.text
    ctx = v2_client.app.state.demo.context.model_dump(mode="json")
    ctx.update(event_at="2026-12-20T10:00:00+08:00", boarding_at="2026-12-20T08:00:00+08:00")
    assert v2_client.post("plan/recalculate", json={
        "plan_ref": ref, "base_revision": 1, "context": ctx,
    }).status_code == 200
    new = push(v2_client, ref).json()
    assert "DTSTART:20261220T020000Z" in new["ics_content"]
    assert "SEQUENCE:1" in new["ics_content"] and uid in new["ics_content"]
    assert "天隆寺" not in new["markdown_card"] and "非工作日" in new["markdown_card"]


def test_owner_and_expiry_checked_before_channel(v2_client, ref):
    plans = v2_client.app.state.plans
    sid = v2_client.cookies["fm_sid"]
    now = plans.clock()
    v2_client.cookies.clear()
    response = push(v2_client, ref, "wecom", URLS["wecom"])
    assert response.status_code == 404 and response.json()["error"]["code"] == "PLAN_NOT_FOUND"
    plans.clock = lambda: now + plans.ttl_seconds + 1
    assert push(v2_client, ref).status_code == 404
    v2_client.cookies.clear()
    v2_client.cookies.set("fm_sid", sid)
    expired = push(v2_client, ref, "feishu", URLS["feishu"])
    assert expired.status_code == 410 and expired.json()["error"]["code"] == "PLAN_EXPIRED"


@pytest.mark.parametrize(("channel", "url"), [
    ("feishu", None), ("wecom", "http://127.0.0.1/private"),
    ("feishu", URLS["wecom"]), ("wecom", URLS["feishu"]),
    ("feishu", URLS["feishu"] + "/../x"), ("wecom", URLS["wecom"] + "&key=extra"),
    ("wecom", "https://qyapi.weixin.qq.com/cgi-bin/webhook/send-extra?key=key"),
    ("feishu", "https://open.feishu.cn.example.org/open-apis/bot/v2/hook/test"),
    ("feishu", "https://open.feishu.cn@localhost/open-apis/bot/v2/hook/test"),
    ("feishu", URLS["feishu"] + "#invalid"), ("feishu", "z" * 2049),
])
def test_webhook_allowlist(v2_client, ref, channel, url):
    response = push(v2_client, ref, channel, url)
    assert response.status_code == 422 and response.json()["error"]["code"] == "INVALID_WEBHOOK_URL"
    assert "offline-mock" not in response.text


@pytest.mark.parametrize(("channel", "ack", "success"), [
    ("feishu", {"code": 0}, True), ("feishu", {"StatusCode": 0}, True),
    ("wecom", {"errcode": 0}, True), ("wecom", {"errcode": 500}, False),
    ("feishu", {"code": 19024, "StatusCode": 0}, False), ("wecom", {"code": 0}, False),
    ("wecom", {"errcode": False}, False), ("wecom", None, False),
    ("feishu", "timeout", False), ("wecom", "redirect", False),
])
def test_webhook_ack_and_hidden_secret(v2_client, ref, channel, ack, success, mock_http, caplog):
    caplog.set_level(logging.DEBUG)
    seen = []

    def handler(request):
        assert request.method == "POST" and str(request.url) == URLS[channel]
        assert request.extensions["timeout"]["read"] == 5
        payload = json.loads(request.content)
        if channel == "feishu":
            assert payload["msg_type"] == "interactive"
            seen.append(payload["card"]["elements"][0]["content"])
        else:
            assert payload["msgtype"] == "markdown"
            seen.append(payload["markdown"]["content"])
        if ack == "timeout":
            raise httpx.ReadTimeout("private")
        if ack == "redirect":
            return httpx.Response(302, headers={"Location": "https://external.invalid"})
        return httpx.Response(200, json=ack)

    mock_http(handler)
    response = push(v2_client, ref, channel, URLS[channel])
    data = response.json()
    assert response.status_code == 200 and data["delivered"] is success
    assert seen == [data["markdown_card"]] and data["channel"] == channel
    assert "offline-mock" not in caplog.text and "offline-mock" not in response.text


def rows(client):
    def query():
        return [dict(row) for row in client.app.state.db.execute("SELECT * FROM experience_rating")]
    return client.portal.call(query)


@pytest.mark.parametrize("target", ["post", "shuttle", "food", "lodging"])
def test_rating_pending_only_and_masked(v2_client, target):
    body = dict(RATING, target_type=target, vote="outdated_or_pitfall",
                comment="现场入口改在另一侧了，联系电话 13800138000")
    response = v2_client.post("experiences/rate", json=body)
    assert response.status_code == 201 and "13800138000" not in response.text
    result = response.json()
    assert result == {"rating_id": result["rating_id"], "status": "pending_review",
                      "message": "感谢评判！你的反馈已进入核验队列，审核后将帮助下一位来宁伙伴。"}
    row, = rows(v2_client)
    assert row["id"] == result["rating_id"] and row["owner_session"] == v2_client.cookies["fm_sid"]
    assert row["status"] == "pending_review" and row["vote"] == "outdated_or_pitfall"
    assert row["pii_checked"] == row["consent"] == row["pii_redacted"] == 1
    assert "13800138000" not in str(row) and "＊" in row["safe_comment"]
    assert v2_client.get("experiences").json() == {"items": [], "my_submissions": []}


@pytest.mark.parametrize("extra", [
    {"comment": "加我微信visitor_12345包入住"}, {"comment": "电话13800138000"},
    {"comment": "扫码进群，保证有房"}, {"comment": "看 https://fake.example 来领券"},
    {"comment": "加\u200b我ＶＸ免审核"}, {"comment": "邮箱 fake@example.org"},
    {"target_id": "13800138000"}, {"target_id": "加我微信visitor_12345"},
])
def test_rating_lead_or_unusable_pii_rejected(v2_client, extra):
    result = v2_client.post("experiences/rate", json=RATING | extra)
    assert result.status_code == 422 and result.json()["error"]["code"] == "PII_DETECTED"
    assert not any(secret in result.text for secret in ("visitor_12345", "13800138000", "fake.example"))
    assert rows(v2_client) == []


@pytest.mark.parametrize("invalid", [
    {"target_type": "other"}, {"vote": "like"}, {"venue": "nanjing"}, {"consent": False},
    {"consent": "true"}, {"status": "verified"}, {"target_id": " "}, {"comment": "长" * 501},
])
def test_rating_strict_validation(v2_client, invalid):
    response = v2_client.post("experiences/rate", json=RATING | invalid)
    assert response.status_code == 422 and rows(v2_client) == []


def test_without_comment_and_existing_database(v2_client):
    response = v2_client.post("experiences/rate", json=RATING)
    assert response.status_code == 201 and rows(v2_client)[0]["safe_comment"] is None
    connection = sqlite3.connect(":memory:")
    try:
        connection.executescript(DEFAULT_MIGRATION_PATH.read_text(encoding="utf-8"))
        connection.execute("INSERT INTO catalog(version,payload) VALUES ('old', ?)",
                           (json.dumps({"version": "old", "rules": []}),))
        initialize_database(connection)
        initialize_database(connection)
        assert connection.execute("SELECT version FROM catalog").fetchone() == ("old",)
        assert connection.execute("SELECT strict FROM pragma_table_list WHERE name = 'experience_rating'").fetchone() == (1,)
        with pytest.raises(sqlite3.IntegrityError, match="pending only"):
            connection.execute("INSERT INTO experience_rating(id,status) VALUES ('test','verified')")
    finally:
        connection.close()
