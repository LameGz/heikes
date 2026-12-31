"""MVP v5 路由器、三层证据、场点实况脉搏与群聊求证卡契约。"""

from datetime import datetime
from typing import Annotated, Literal as L

from pydantic import Field as F, StrictBool, field_validator

from .base import Ad, Fact, Fit, Light, M, Purpose
from .cards import ActionCardBundle, PlanResponse
from .claim import ExtractedClaim
from .companion import RecalledMemory
from .intent import (
    Citation, ClarificationPrompt, CompanyIntel, HotelPolicyAdvice,
    LocalHighlights, RolePrepBrief, WeatherSnapshot, WebSearchResult,
)
from .route import RoutePlan
from .verdict import VerificationVerdict
from .visit import VisitContext

PrimaryRoute = L["POLICY", "EXPERIENCE", "SOCIAL", "GUIDE"]
ControlAction = L["NONE", "CLARIFY", "UPDATE", "UNSUPPORTED"]
SegmentKind = L["attributed_claim", "user_fact", "user_goal", "hypothetical", "control"]
CapabilityState = L["available", "partial", "stale", "unsupported"]
ObservationType = L["queue", "shuttle_wait", "gate_access", "visitor_reg", "canteen", "lodging_exp"]
ObservationStatus = L["reported", "corroborated", "disputed", "confirmed", "stale", "revoked"]
ShareQuestionType = L["gate_access", "shuttle_wait", "queue", "visitor_reg", "canteen"]
PulseVenueId = L["yunmicheng", "nanjing_south", "tianlongsi"]
PulseSpotId = L["east_gate", "west_gate", "south_gate", "north_gate", "tianlongsi_exit3", "canteen"]
ShareTimeWindow = L["now", "today_morning", "today_afternoon", "today_evening", "today"]


class UtteranceSegment(M):
    kind: SegmentKind
    start: int = F(ge=0)
    end: int = F(gt=0)
    text: str
    subject_owner: L["self", "third_party", "other_person", "system"] = "self"
    refers_to_segment: int | None = None


class CoreferenceBinding(M):
    field: str
    surface: str
    resolved_value: str
    from_segment: int
    resolution: L["explicit_coreference", "direct"] = "explicit_coreference"
    status: L["inferred", "confirmed"] = "inferred"


class PartitionResult(M):
    raw_masked: str
    segments: list[UtteranceSegment] = F(default_factory=list)
    attributed_claim_text: str = ""
    user_fact_text: str = ""
    user_goal_text: str = ""
    hypothetical_text: str = ""
    control_flags: list[L["no_save", "no_memory_learn", "no_external_search", "no_publish"]] = F(default_factory=list)
    for_other_person: StrictBool = False
    is_hypothetical: StrictBool = False
    coreferences: list[CoreferenceBinding] = F(default_factory=list)


class RouteTask(M):
    id: str
    intent: str
    route: PrimaryRoute
    depends_on: list[str] = F(default_factory=list)


class ScopeSpec(M):
    city: str = "南京"
    city_explicit: StrictBool = False
    city_known: StrictBool = True
    venue_id: str | None = None
    spot_id: str | None = None
    purpose: Purpose | None = None
    target_company: str | None = None
    target_role: str | None = None


class CapabilityMatrix(M):
    policy: CapabilityState = "unsupported"
    transit: CapabilityState = "unsupported"
    venue_ops: CapabilityState = "unsupported"
    social_pulse: CapabilityState = "unsupported"
    public_experience: CapabilityState = "available"


class ExecutionPolicy(M):
    allowed_tools: list[str] = F(default_factory=list)
    fast_path: StrictBool = True
    external_search: StrictBool = False
    allow_episode_write: StrictBool = False
    allow_memory_learn: StrictBool = False
    allow_demo_fallback: StrictBool = False
    requires_confirmation: StrictBool = False


class RouteDecision(M):
    primary_route: PrimaryRoute
    control_action: ControlAction = "NONE"
    tasks: list[RouteTask] = F(default_factory=list)
    scope: ScopeSpec
    capabilities: CapabilityMatrix
    personal_slots: dict[str, str | int | bool | None] = F(default_factory=dict)
    missing_required_slots: list[str] = F(default_factory=list)
    confidence_intent: float = F(ge=0.0, le=1.0)
    confidence_entity: float = F(ge=0.0, le=1.0)
    execution: ExecutionPolicy
    response_mode: L[
        "policy_answer", "claim_verdict", "social_pulse", "guide_plan", "hybrid_decision", "clarify", "unsupported"
    ]
    reasons: list[str] = F(default_factory=list)


class RuleEvidenceItem(M):
    """L1 硬规则裁定项。"""
    claim_id: str
    quote: str
    kind: str
    fact: Fact
    fit: Fit
    ad: Ad
    light: Light
    reasons: list[str] = F(default_factory=list)
    action: str
    evidence: list[str] = F(default_factory=list)


class FieldPulseSummary(M):
    """L2 场点结构化实况脉搏聚合（绝不冒充官方规则）。"""
    venue_id: str
    spot_id: str
    obs_type: ObservationType
    status: ObservationStatus
    total_valid: int = F(ge=0)
    independent_sources: int = F(ge=0)
    leading_value: str | None = None
    leading_count: int = F(ge=0)
    dissent_count: int = F(ge=0)
    breakdown: dict[str, int] = F(default_factory=dict)
    latest_observed_at: str | None = None
    freshness_window_minutes: int = F(gt=0)
    summary_text: str
    disclaimer: str = "来自访客结构化实测，仅作近期现场参考，不替代官方公告。"


class PublicClueItem(M):
    """L3 公开经验提纯线索。"""
    title: str
    url: str
    site_name: str
    snippet: str
    category: str
    verified_official: StrictBool = False


class EvidenceLayers(M):
    """三层证据严格分离展示。"""
    l1_rules: list[RuleEvidenceItem] = F(default_factory=list)
    l2_field_pulse: list[FieldPulseSummary] = F(default_factory=list)
    l3_public_clues: list[PublicClueItem] = F(default_factory=list)
    ad_warnings: list[str] = F(default_factory=list)


class DecisionDiff(M):
    """安全版决策解释卡（仅调整排序/提示，绝不篡改基准预算与政策资格）。"""
    area: str
    before: str
    after: str
    because: str
    evidence: list[str] = F(default_factory=list)
    changes: list[L["recommendation_order", "risk_highlight", "prep_priority", "plan_b_promoted"]] = F(
        default_factory=lambda: ["recommendation_order"]
    )
    unchanged: list[str] = F(
        default_factory=lambda: ["baseline_budget", "policy_eligibility", "booking_status"]
    )


class PolicyFactItem(M):
    rule_id: str
    title: str
    status: L["active", "expired", "conditional", "unsupported"]
    summary: str
    evidence: list[str] = F(default_factory=list)
    sources: list[Citation] = F(default_factory=list)


class DispatchRequest(M):
    user_message: str = F(min_length=1, max_length=2000)
    quoted_post_text: Annotated[str, F(max_length=4000)] | None = None
    mode_hint: L["auto", "verify", "policy", "social", "guide"] = "auto"
    decision_id: str | None = F(None, max_length=64)
    override_context: VisitContext | None = None
    save_episode: StrictBool = False
    use_live_llm: StrictBool = False
    allow_external_search: StrictBool = False

    @field_validator("user_message")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("EMPTY_MESSAGE")
        return value


class DispatchResponse(M):
    decision_id: str
    input_revision: int = F(ge=1)
    result_revision: int = F(ge=1)
    ruleset_version: str
    partition: PartitionResult
    route: RouteDecision
    headline: str
    direct_answer: str
    evidence: EvidenceLayers
    policy_facts: list[PolicyFactItem] = F(default_factory=list)
    decision_diffs: list[DecisionDiff] = F(default_factory=list)
    clarification: ClarificationPrompt | None = None
    suggested_actions: list[str] = F(default_factory=list)
    # 仅在 GUIDE 或复合任务需要时才填充，绝不在纯 POLICY/EXPERIENCE/SOCIAL 中伪造行程
    plan: PlanResponse | None = None
    route_plan: RoutePlan | None = None
    weather_snapshot: WeatherSnapshot | None = None
    hotel_policy_advice: HotelPolicyAdvice | None = None
    local_highlights: LocalHighlights | None = None
    company_intel: CompanyIntel | None = None
    role_prep_brief: RolePrepBrief | None = None
    recalled_memories: list[RecalledMemory] = F(default_factory=list)
    executed_nodes: list[str] = F(default_factory=list)
    latency_ms: float = F(ge=0)
    persisted_episode_id: str | None = None


# ===== 场点结构化实况（Venue Pulse）与隐私隔离求证卡（ShareRequest） =====

class FieldObservationInput(M):
    venue_id: PulseVenueId = "yunmicheng"
    spot_id: PulseSpotId = "east_gate"
    obs_type: ObservationType
    obs_value: str = F(min_length=1, max_length=64)
    wait_bucket: L["lt_5m", "5_15m", "15_30m", "gt_30m"] | None = None
    visitor_type: L["general", "with_invite", "with_qr", "other"] = "general"
    observed_at: datetime | None = None


class FieldObservationReceipt(M):
    observation_id: str
    deduplicated: StrictBool = False
    status: ObservationStatus
    expires_at: str
    pulse: FieldPulseSummary


class ShareCardCreateInput(M):
    decision_id: str | None = F(None, max_length=64)
    question_type: ShareQuestionType
    venue_id: PulseVenueId = "yunmicheng"
    spot_id: PulseSpotId = "east_gate"
    time_window: ShareTimeWindow = "today"
    ttl_hours: int = F(default=12, ge=1, le=48)


class ShareCardPublicView(M):
    """公开分享视图：全部字段白名单枚举化，物理杜绝姓名、公司、岗位、行程或 PII 泄露。"""
    share_id: str
    question_type: ShareQuestionType
    venue_id: PulseVenueId
    spot_id: PulseSpotId
    time_window: ShareTimeWindow
    question_text: str
    answer_options: list[dict[str, str]]
    status: L["open", "closed", "expired"]
    expires_at: str
    pulse: FieldPulseSummary


class ShareCardRespondInput(M):
    obs_value: str = F(min_length=1, max_length=64)
    wait_bucket: L["lt_5m", "5_15m", "15_30m", "gt_30m"] | None = None
    visitor_type: L["general", "with_invite", "with_qr", "other"] = "general"


class ModerationActionInput(M):
    actor: str = F(min_length=2, max_length=64)
    reason: str = F(min_length=2, max_length=200)


class ModerationResult(M):
    target_id: str
    status: str
    log_id: str
    pulse: FieldPulseSummary | None = None
