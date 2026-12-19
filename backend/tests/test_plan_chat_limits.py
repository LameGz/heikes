"""通过主应用验证行程问答的请求边界与统一错误响应。"""

import json

import pytest


def sized_context(byte_count):
    context = {"note": "南京" * 2500}
    size = len(json.dumps(context, ensure_ascii=False).encode("utf-8"))
    context["note"] += "x" * (byte_count - size)
    return context


@pytest.mark.parametrize("overrides", [
    pytest.param({"plan_context": sized_context(16 * 1024 + 1)}, id="one-byte-over"),
    pytest.param({"plan_context": {"route": [{"legs": [{"stops": [{}]}]}]}}, id="seven-levels"),
    pytest.param({"history": [{"role": "user", "content": "怎么走？"}] * 13}, id="thirteen-turns"),
    pytest.param({"history": [{"role": "assistant", "content": "问" * 801}]}, id="long-content"),
])
def test_chat_rejects_excess_input_without_echo(v2_client, overrides):
    body = {"message": "预算是多少？", "plan_context": {}, **overrides}
    response = v2_client.post("plan/chat", json=body)
    assert response.status_code == 422
    assert response.json() == {"error": {
        "code": "INVALID_CONTEXT", "message": "请检查行程与请求字段。",
        "fields": [], "retryable": False,
    }}


def test_chat_accepts_exact_utf8_limit(v2_client):
    response = v2_client.post("plan/chat", json={"message": "你好", "plan_context": sized_context(16 * 1024)})
    assert response.status_code == 200


def test_chat_accepts_six_levels_and_full_history(v2_client):
    context = {"plan": {"cards": {"interview_day": {"travel": [{"detail": "从南门进园"}]}}}}
    response = v2_client.post("plan/chat", json={
        "message": "怎么走？", "plan_context": context,
        "history": [{"role": "user", "content": "问" * 800}] * 12,
    })
    assert response.status_code == 200
    assert "从南门进园" in response.json()["reply"]


def test_chat_accepts_plan_snapshot(v2_client):
    context = {
        "purpose": "interview", "arrival_hub": "南京南站", "event_time": "10:00",
        "weather": {"temp": 12, "desc": "多云"},
        "route_plan": {"metro_line": "地铁1号线", "stations": [{"name": "天隆寺"}]},
        "company_intel": {"company_name": "示例科技", "interview_focus": ["项目经历"]},
        "budget": {"total": 390, "items": [{"title": "住宿", "amount": 240}]},
    }
    response = v2_client.post("plan/chat", json={"message": "预算是多少？", "plan_context": context})
    assert response.status_code == 200
    assert "390 元" in response.json()["reply"]
