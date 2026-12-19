"""三阶段四维行动卡与计划响应契约。"""

from typing import Literal as L

from pydantic import Field as F, StrictBool

from .base import Light, M, Nat, Pos
from .claim import ExtractedClaim
from .verdict import ProviderBundle, VerificationVerdict

Dimension = L["stay", "travel", "wear", "avoid"]
RefreshFeature = L["route", "weather"]


class Card(M):
    id: str
    code: str
    title: str
    detail: str
    light: Light | None = None
    claim_ids: list[str] = F(default_factory=list)
    evidence: list[str] = F(default_factory=list)
    action: str | None = None


class StageCards(M):
    stay: list[Card] = F(default_factory=list)
    travel: list[Card] = F(default_factory=list)
    wear: list[Card] = F(default_factory=list)
    avoid: list[Card] = F(default_factory=list)


class ActionCardBundle(M):
    before_departure: StageCards = F(default_factory=StageCards)
    on_arrival: StageCards = F(default_factory=StageCards)
    interview_day: StageCards = F(default_factory=StageCards)


class PlanResponse(M):
    plan_ref: str = F(min_length=16, max_length=128)
    revision: Pos
    ruleset_version: str
    claims: list[ExtractedClaim] = F(default_factory=list)
    verdicts: list[VerificationVerdict] = F(default_factory=list)
    cards: ActionCardBundle
    providers: ProviderBundle = F(default_factory=ProviderBundle)
    coverage: L["complete", "partial", "none"]
    status: L["ok", "partial"] = "ok"
    extraction_invocations: Nat = 0
    llm_reused: StrictBool = False
    refresh_required: list[RefreshFeature] = F(default_factory=list)