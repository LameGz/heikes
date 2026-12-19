"""只查目标企业的公开信息。MCP 不可用时回到可溯源的本地档案或通用核查清单。"""

from pydantic import HttpUrl

from app.engine.companies import CAMPUS, DIRECTORY
from app.engine.transit_graph import ADDRESS
from app.mcp.client import call_json, open_session
from app.privacy.redaction import mask_pii
from app.schemas.intent import Citation, CompanyIntel

TOOLS = ("get_company_intel", "company_intel", "get_company_info", "get_company_profile", "search_company")
DISCLAIMER = "公开资料仅供准备，面试地点以邀请函为准。准备建议不代表实际考题或员工评价。"
FOCUS = ["研发岗可准备一个项目，说明技术取舍和验证结果", "职能岗可举例说明如何跨团队协作和衡量成效"]


def directory_intel(target: str | None) -> CompanyIntel:
    profile = DIRECTORY.get((target or "").casefold())
    if profile:
        name, location, industry = profile.aliases[0], profile.location, profile.industry
        sources = list(profile.sources)
        disclaimer = DISCLAIMER
        if profile.distance_km is not None:
            disclaimer += "距离为公开参考点至云密城L栋的直线估算。"
    elif target:
        name, location, industry = target, "办公地点待确认", "行业待核实"
        sources = []
        disclaimer = "该企业未收录，仅提供通用核查清单，未确认其入驻软件谷或云密城。"
    else:
        name, location, industry = "软件谷云密城入驻科技企业通用面试指引", ADDRESS, "软件与信息技术服务（通用）"
        sources = [CAMPUS]
        disclaimer = "未指定企业，仅提供园区通用指引，具体单位与楼栋以邀请函为准。"
    return CompanyIntel(
        company_name=name, detected_from_query=bool(target), industry=industry, park_location=location,
        distance_to_yunmicheng_km=profile.distance_km if profile else None,
        interview_focus=[profile.focus, FOCUS[1]] if profile else FOCUS.copy(),
        reputation_notes=["核对招聘主体、签约单位和实际工作地点。", "向面试官确认团队职责、交付节奏和考核方式。"],
        gate_tips="请邀请方发来地图定位、楼栋和访客入口，确认是否需要预约登记。",
        source_mode="curated_valley_directory", sources=sources, disclaimer=disclaimer,
    )


def _public_text(value: str) -> str:
    if not isinstance(value, str) or not (1 <= len(value.strip()) <= 120) or mask_pii(value) != value:
        raise ValueError("INVALID_COMPANY_FIELD")
    return value.strip()


def _source(data: dict) -> Citation:
    url = HttpUrl(data["url"])
    if url.username or url.password or url.query or url.fragment or mask_pii(str(url)) != str(url):
        raise ValueError("INVALID_COMPANY_SOURCE")
    return Citation(title=_public_text(data["title"]), url=str(url))


def _live_intel(data: dict, target: str) -> CompanyIntel:
    # 只采纳带公开来源的同名企业事实。口碑、考题、门禁建议不透传第三方自由文本。
    name = _public_text(data["company_name"])
    profile = DIRECTORY.get(target.casefold())
    if name.casefold() != target.casefold() and not (profile and DIRECTORY.get(name.casefold()) is profile):
        raise ValueError("COMPANY_MISMATCH")
    sources = [_source(item) for item in data["sources"][:4]]
    if not sources:
        raise ValueError("MISSING_SOURCES")
    base = directory_intel(target)
    return CompanyIntel(
        company_name=name, detected_from_query=True, industry=_public_text(data["industry"]),
        park_location=_public_text(data["park_location"]),
        distance_to_yunmicheng_km=data.get("distance_to_yunmicheng_km"),
        interview_focus=base.interview_focus, reputation_notes=base.reputation_notes, gate_tips=base.gate_tips,
        source_mode="company_mcp_live", sources=sources, disclaimer="企业信息来自 MCP，准备建议由本地生成。" + DISCLAIMER,
    )


class CompanyIntelProvider:
    def __init__(self, endpoint: str):
        self.endpoint = endpoint

    async def _lookup(self, target: str) -> dict:
        async with open_session(self.endpoint) as session:
            tools = {tool.name: tool for tool in (await session.list_tools()).tools}
            for name in TOOLS:
                if name in tools:
                    properties = tools[name].input_schema.get("properties", {})
                    key = next((k for k in ("company_name", "name", "keyword", "query") if k in properties),
                               "company_name")
                    return await call_json(session, name, {key: target})
        return {}

    async def fetch(self, target: str | None) -> CompanyIntel:
        if self.endpoint and target:
            try:
                data = await self._lookup(target)
                return _live_intel(data.get("company_intel", data), target)
            except Exception:
                # 传输层可能抛出异常组，异常内容可能含端点凭据。
                pass
        return directory_intel(target)
