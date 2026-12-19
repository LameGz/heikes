"""对话编排的请求、可核验结果与供应商状态。"""

from datetime import datetime
from typing import Literal

from pydantic import Field, StrictBool, field_validator

from .base import Fit, M, Purpose
from .cards import PlanResponse
from .companion import RecalledMemory
from .route import RoutePlan
from .visit import VisitContext


class OrchestrateInput(M):
    episode_id: str | None = Field(None, max_length=128)
    user_message: str = Field(min_length=1, max_length=2000)
    override_context: VisitContext | None = None
    custom_post_text: str | None = Field(None, max_length=4000)
    use_live_llm: StrictBool = True
    auto_fetch_community: StrictBool = True

    @field_validator("user_message")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("EMPTY_MESSAGE")
        return value


class Intent(M):
    context: VisitContext
    requested_city: str = "南京"
    city_supported: bool = True
    purpose: Purpose
    arrival_hub: str | None
    target_company: str | None = None
    target_role: str | None = None
    needs_lodging: StrictBool
    hotel_self_booked: StrictBool
    asks_food: StrictBool
    asks_community: StrictBool
    asks_policy: StrictBool
    source: Literal["llm", "local"]
    assumptions: list[str]


class RoutingStep(M):
    step: Literal["intent_router", "policy_engine", "weather_mcp", "map_mcp", "community_mcp",
                  "company_intel", "hybrid_summary"]
    label: str
    status: Literal["ok", "degraded", "unavailable"]
    duration_ms: float = Field(ge=0)
    detail: str


class WeatherPoint(M):
    time: datetime | None = None
    temperature_2m: float | None = Field(None, ge=-80, le=60)
    apparent_temperature: float | None = Field(None, ge=-100, le=90)
    precipitation_probability: float | None = Field(None, ge=0, le=100)
    weather_code: int | None = Field(None, ge=0, le=99)
    description: str | None = None


class WeatherSnapshot(WeatherPoint):
    source: Literal["open_meteo", "wttr", "amap", "none"] = "none"
    status: Literal["ok", "degraded", "unavailable", "disabled"] = "unavailable"
    hourly: list[WeatherPoint] = Field(default_factory=list)
    event: WeatherPoint | None = None


class Citation(M):
    title: str
    url: str


class RolePrepBrief(M):
    headline: str
    interview_format: list[str]
    prep_methods: list[str]
    pitfalls: list[str]
    source_count: int = Field(ge=0)
    sources: list[Citation]


class CompanyIntel(M):
    company_name: str
    detected_from_query: StrictBool
    industry: str
    park_location: str
    distance_to_yunmicheng_km: float | None = Field(ge=0)
    interview_focus: list[str]
    reputation_notes: list[str]
    gate_tips: str
    source_mode: Literal["company_mcp_live", "curated_valley_directory", "general_guidance"]
    sources: list[Citation]
    disclaimer: str


class KGSummary(M):
    node_count: int = Field(ge=0)
    edge_count: int = Field(ge=0)
    key_relations: list[str]


class AdviceTier(M):
    title: str
    detail: str
    evidence: list[str]
    sources: list[Citation]


class HotelPolicyAdvice(M):
    summary: str
    tiers: list[AdviceTier] = Field(min_length=3, max_length=3)


class ShuttleAdvice(M):
    fit: Fit
    detail: str
    evidence: list[str]


class LocalHighlights(M):
    reputation: str
    food: list[str]
    lodging: list[str]
    shuttle: ShuttleAdvice
    disclaimer: str


class CommunityPost(M):
    id: str
    platform: Literal["小红书", "牛客"]
    title: str
    text: str
    source_mode: Literal["xhs_mcp_live", "curated_snapshot"]
    label: str


class WebSearchResult(M):
    title: str
    url: str
    site_name: str
    snippet: str
    category: Literal["company_role", "community_guide"]
    source: Literal["tinyfish_live"] = "tinyfish_live"


class ClarificationOption(M):
    label: str
    append_text: str
    from_memory: bool = False


class ClarificationPrompt(M):
    missing_slot: Literal["company", "role", "lodging", "city"]
    question: str
    options: list[ClarificationOption]


class OrchestrateResponse(M):
    episode_id: str
    clarification: ClarificationPrompt | None = None
    intent: Intent
    routing_trace: list[RoutingStep]
    weather_snapshot: WeatherSnapshot
    hotel_policy_advice: HotelPolicyAdvice
    local_highlights: LocalHighlights
    community_posts: list[CommunityPost]
    combined_post_text: str
    hybrid_summary: str
    plan: PlanResponse
    kg_summary: KGSummary
    company_intel: CompanyIntel
    route_plan: RoutePlan
    web_intel: list[WebSearchResult] = Field(default_factory=list)
    role_prep_brief: RolePrepBrief | None = None
    recalled_memories: list[RecalledMemory] = Field(default_factory=list)
    graph_nodes: list[str] = Field(default_factory=list)
