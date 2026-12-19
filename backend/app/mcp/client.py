"""社区与企业检索共用的 MCP 会话和 JSON 结果解析。"""

import asyncio
import json
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from app.providers.transport import private_request


@asynccontextmanager
async def open_session(endpoint: str):
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    # Streamable HTTP 已支持 JSON 和 SSE 响应，另兼容传统 /sse 端点。
    transport = streamable_http_client
    if urlsplit(endpoint).path.rstrip("/").endswith("/sse"):
        from mcp.client.sse import sse_client
        transport = sse_client
    with private_request():
        async with asyncio.timeout(6), transport(endpoint) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                yield session


async def call_json(session, name: str, arguments: dict) -> dict:
    result = await session.call_tool(name, arguments)
    if result.is_error:
        return {}
    data = result.structured_content
    if data is None:
        for part in result.content:
            if part.type == "text":
                try:
                    data = json.loads(part.text)
                    break
                except ValueError:
                    continue
    if isinstance(data, list):
        return {"items": data}
    return data if isinstance(data, dict) else {}
