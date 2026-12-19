"""只读社区 MCP。检索词来自固定词表，不返回作者、链接或访问令牌。"""

import asyncio
import re
import secrets
from abc import ABC, abstractmethod
from itertools import zip_longest

from pydantic import TypeAdapter

from app.config import DATA_ROOT
from app.engine.intent import OCCASION
from app.mcp.client import call_json, open_session
from app.privacy.redaction import mask_pii
from app.schemas.intent import CommunityPost, Intent


def _clean(value: str, limit: int) -> str:
    text = re.sub(r"https?://[^\s，。]+|<[^>]+>", "", value, flags=re.I)
    return mask_pii(text).strip()[:limit]


class CommunitySourceAdapter(ABC):
    platform: str

    def __init__(self, endpoint: str):
        self.endpoint = endpoint

    async def search(self, keyword: str) -> list[CommunityPost]:
        async with open_session(self.endpoint) as session:
            return await self._fetch(session, keyword)

    @abstractmethod
    async def _fetch(self, session, keyword: str) -> list[CommunityPost]:
        raise NotImplementedError

    def _post(self, title: str, body: str, post_id: str) -> CommunityPost | None:
        if not isinstance(title, str) or not isinstance(body, str):
            return None
        title, body = _clean(title, 100), _clean(body, 900)
        if not body or not re.search(r"云密城|软件谷|天隆寺|宁青驿站|南京", title + body):
            return None
        uid = str(post_id)
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", uid) or mask_pii(uid) != uid:
            uid = secrets.token_hex(8)
        prefix = "xhs" if self.platform == "小红书" else "nc"
        # 二值枚举区分实时/示范，具体提供方以 platform 为准。
        return CommunityPost(id=f"{prefix}-{uid}", platform=self.platform, title=title or "来宁经验",
                             text=body, source_mode="xhs_mcp_live", label=f"{self.platform}实时 MCP · 待核验")


class XiaohongshuAdapter(CommunitySourceAdapter):
    platform = "小红书"

    async def _fetch(self, session, keyword: str) -> list[CommunityPost]:
        data = await call_json(session, "search_feeds", {"keyword": keyword})
        posts = []
        for item in (data.get("feeds") or data.get("items") or [])[:6]:
            if not isinstance(item, dict):
                continue
            card = item.get("noteCard") or item
            title = card.get("displayTitle") or card.get("title") or ""
            body = card.get("desc") or card.get("text") or card.get("content")
            feed_id, token = item.get("id"), item.get("xsecToken")
            if not body and feed_id and token:
                details = await call_json(session, "get_feed_detail", {"feed_id": feed_id, "xsec_token": token})
                note = (details.get("data") or details).get("note") or {}
                title, body = note.get("title") or title, note.get("desc")
            post = self._post(title, body, feed_id or "")
            if post:
                posts.append(post)
            if len(posts) == 3:
                break
        return posts


class NowcoderAdapter(CommunitySourceAdapter):
    platform = "牛客"

    async def _fetch(self, session, keyword: str) -> list[CommunityPost]:
        data = await call_json(session, "nowcoder_search", {
            "query": keyword, "type": "discuss", "page": 1, "response_format": "json",
        })
        posts = []
        for item in (data.get("items") or [])[:6]:
            if not isinstance(item, dict):
                continue
            uid = item.get("id") or item.get("postId") or ""
            if not uid and isinstance(item.get("url"), str):
                path = re.search(r"/(?:discuss|feed/main/detail)/([a-zA-Z0-9_-]+)", item["url"])
                uid = path[1] if path else ""
            title = item.get("title") or ""
            body = item.get("content") or item.get("text") or item.get("summary") or item.get("snippet")
            if not body and uid and re.fullmatch(r"[a-zA-Z0-9_-]+", str(uid)):
                details = await call_json(session, "nowcoder_get_discussion", {
                    "url": str(uid), "response_format": "json",
                })
                body = details.get("content") or details.get("text")
            post = self._post(title, body, uid)
            if post:
                posts.append(post)
            if len(posts) == 3:
                break
        return posts


class CommunityProvider:
    def __init__(self, xhs_url: str, nowcoder_url: str):
        self.adapters = [adapter(url) for adapter, url in (
            (XiaohongshuAdapter, xhs_url), (NowcoderAdapter, nowcoder_url)
        ) if url]
        self.samples = TypeAdapter(list[CommunityPost]).validate_json(
            (DATA_ROOT / "community_snapshots.json").read_text(encoding="utf-8")
        )

    async def fetch(self, intent: Intent) -> list[CommunityPost]:
        purpose = OCCASION[intent.purpose]
        query = f"南京 软件谷 云密城 {purpose}"
        if intent.asks_food:
            query += " 美食"
        if intent.needs_lodging:
            query += " 住宿"
        # 单个平台超时或协议异常不拖垮其他来源。异常可能含令牌，不记录异常文本。
        results = await asyncio.gather(*(
            a.search(f"南京 云密城 {purpose}" if a.platform == "牛客" else query)
            for a in self.adapters
        ), return_exceptions=True)
        live = [group for group in results if isinstance(group, list)]
        selected: list[CommunityPost] = []
        for group in zip_longest(*live):
            for post in group:
                if post and not any(p.text == post.text or p.id == post.id for p in selected):
                    selected.append(post)
                if len(selected) == 3:
                    return selected
        if len(selected) >= 2:
            return selected
        samples = [p for p in self.samples if purpose in p.text or p.id in (
            "sample-xhs-stay", "sample-xhs-tianlongsi"
        )]
        samples.sort(key=lambda p: (
            not (intent.asks_policy and p.id == "sample-xhs-stay"),
            not (intent.asks_food and p.id == "sample-xhs-tianlongsi"),
            purpose not in p.text,
        ))
        return (selected + samples)[:3]
