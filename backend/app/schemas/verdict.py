"""核验裁定与外部依赖状态契约。"""

from typing import Annotated, Literal as L

from pydantic import Field as F

from .base import Ad, Fact, Fit, Light, M, Txt


class VerificationVerdict(M):
    claim_id: Txt
    fact: Fact
    fit: Fit
    ad: Ad
    light: Light
    evidence: list[Txt] = F(default_factory=list)
    reasons: Annotated[list[Txt], F(min_length=1)]
    action: Txt


ProviderName = L["ok", "degraded", "unavailable", "disabled", "not_requested", "refresh_required"]


class ProviderBundle(M):
    llm: ProviderName = "not_requested"
    route: ProviderName = "not_requested"
    weather: ProviderName = "not_requested"