"""两路公开搜索。缓存只存脱敏结果，不保存用户原话或供应商原始响应。"""

import asyncio
from collections import OrderedDict
from itertools import zip_longest
from time import monotonic
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

import httpx
from pydantic import HttpUrl

from app.engine.web_clean import blocked_domain, clean_web_snippet, relevance
from app.privacy.redaction import mask_pii
from app.schemas.intent import Intent, WebSearchResult

from .transport import private_request, provider_client


def _result(row: dict, category: str) -> WebSearchResult | None:
    if not isinstance(row, dict):
        return None
    title = clean_web_snippet(row.get("title"))
    if not title:
        return None
    try:
        url = HttpUrl(row.get("url"))
    except ValueError:
        return None
    if url.username or url.password or not url.host or blocked_domain(url.host):
        return None
    parts = urlsplit(str(url))
    # 去掉分享追踪、访问令牌和片段，保留以文章编号定位的链接。
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query)
                       if k.lower() in {"id", "postid", "articleid", "noteid", "p"}])
    link = urlunsplit((parts.scheme, parts.netloc, parts.path, query, ""))
    if mask_pii(unquote(link)) != unquote(link):
        return None
    snippet = clean_web_snippet(row.get("snippet"), title=title)
    return WebSearchResult(title=title, url=link, site_name=clean_web_snippet(row.get("site_name"), 60) or url.host,
                           snippet=snippet, category=category)


class TinyFishSearchProvider:
    def __init__(self, api_base: str = "", api_key: str = ""):
        self.api_base = api_base.strip()
        self._key = api_key.strip()
        self._cache: OrderedDict[str, tuple[float, list[WebSearchResult]]] = OrderedDict()

    async def _search(self, query: str, category: str, intent: Intent) -> list[WebSearchResult]:
        query = mask_pii(query)
        cached = self._cache.get(query)
        if cached and cached[0] > monotonic():
            return cached[1]
        try:
            with private_request():
                async with provider_client(6) as client, asyncio.timeout(6):
                    response = await client.get(self.api_base, params={"query": query},
                                                headers={"X-API-Key": self._key})
                    response.raise_for_status()
                    data = response.json()
            if not isinstance(data, dict) or not isinstance(data.get("results"), list):
                return []
            ranked = [(score, item) for row in data["results"][:30]
                      if (item := _result(row, category)) and (score := relevance(item, intent))]
            results = [item for _, item in sorted(ranked, key=lambda pair: -pair[0])]
        except (TimeoutError, httpx.HTTPError, httpx.InvalidURL, OSError, ValueError, TypeError):
            return []
        self._cache[query] = (monotonic() + 600, results)
        self._cache.move_to_end(query)
        if len(self._cache) > 256:
            self._cache.popitem(last=False)
        return results

    async def search(self, intent: Intent) -> list[WebSearchResult]:
        if not self.api_base or not self._key:
            return []
        jobs = []
        if intent.purpose == "interview" or intent.target_company:
            focus = " ".join(filter(None, (intent.requested_city, intent.target_company)))
            if intent.city_supported and not intent.target_company:
                focus = "南京软件谷 云密城"
            role = intent.target_role or ""
            query = " ".join(filter(None, (focus, role, "面试经验 牛客 小红书")))
            jobs.append(self._search(query, "company_role", intent))
        extra = {"exam": "考试 考场 笔试", "conference": "参会 签到", "hackathon": "黑客松 参赛"}.get(
            intent.purpose, "")
        if intent.city_supported:
            guide = "南京软件谷 云密城 天隆寺 住宿 吃饭 接驳 避坑"
            jobs.append(self._search(f"{guide} {extra}".strip(), "community_guide", intent))
        groups = await asyncio.gather(*jobs)
        # 同排名交替，避免一路结果占满八条。
        selected, seen = [], set()
        for batch in zip_longest(*groups):
            for result in batch:
                if result is None:
                    continue
                key = result.url.split("://", 1)[1].rstrip("/")
                if key not in seen:
                    selected.append(result.model_copy())
                    seen.add(key)
                if len(selected) == 8:
                    return selected
        return selected
