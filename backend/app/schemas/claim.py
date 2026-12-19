"""原帖输入与原子断言契约；span 始终是等长脱敏原文的码点索引。"""

from typing import Annotated, Literal as L

from pydantic import ConfigDict, Field as F, StrictBool

from .base import Kind, M, Nat, Pos, Txt
from .visit import VisitContext


class RawPostInput(M):
    context: VisitContext
    raw_post_text: Annotated[str, F(max_length=4000)] | None = None
    source: L["paste", "demo"] = "paste"
    allow_remote_extract: StrictBool = False


class ExtractedClaim(M):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)

    start: Nat
    end: Pos
    quote: Txt
    subject: Txt
    kind: Kind
    predicate: L[
        "stay",
        "applications",
        "eligibility",
        "benefit",
        "service",
        "frequency",
        "duration",
        "direct",
        "price",
        "contact",
        "opinion",
        "environment",
    ]
    polarity: L["affirm", "deny", "warning", "uncertain"]
    value: Annotated[float, F(ge=0)] | None = None
    unit: L["day", "time", "CNY", "CNY_month", "minute"] | None = None
    scope: L[
        "single",
        "annual",
        "continuous",
        "daily",
        "workday",
        "historical",
        "unspecified",
    ]
    origin: Txt | None = None
    destination: Txt | None = None
    mode: L["metro", "transit", "walk", "shuttle"] | None = None
    time_limit: Txt | None = None
    conditions: Annotated[list[Txt], F(max_length=8)] = F(default_factory=list)


class Extraction(M):
    claims: Annotated[list[ExtractedClaim], F(max_length=32)] = F(default_factory=list)