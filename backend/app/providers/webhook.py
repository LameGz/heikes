"""限定渠道、域名、固定路径和密钥格式，只承认机器人的业务成功回执。"""

import asyncio
import re

import httpx

from app.errors import ServiceError
from app.schemas.api import Channel

from .transport import private_request

WEBHOOKS = {
    "feishu": re.compile(r"https://open\.feishu\.cn/open-apis/bot/v2/hook/[a-zA-Z0-9_-]+"),
    "wecom": re.compile(r"https://qyapi\.weixin\.qq\.com/cgi-bin/webhook/send\?key=[a-zA-Z0-9_-]+"),
}


async def deliver(channel: Channel, url: str | None, markdown: str) -> bool:
    if not url or not WEBHOOKS[channel].fullmatch(url):
        raise ServiceError("INVALID_WEBHOOK_URL", "webhook_url")
    if channel == "feishu":
        payload = {
            "msg_type": "interactive",
            "card": {"elements": [{"tag": "markdown", "content": markdown}]},
        }
    else:
        payload = {"msgtype": "markdown", "markdown": {"content": markdown}}
    try:
        with private_request():
            async with asyncio.timeout(5), httpx.AsyncClient(timeout=5, follow_redirects=False) as client:
                response = await client.post(url, json=payload)
                response.raise_for_status()
                result = response.json()
                code = (result.get("code", result.get("StatusCode")) if channel == "feishu"
                        else result.get("errcode"))
                return type(code) is int and code == 0
    except (TimeoutError, httpx.HTTPError, ValueError, AttributeError, OSError):
        return False
