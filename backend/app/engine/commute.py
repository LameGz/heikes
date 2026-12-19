"""只核对原帖明示的起终点。"""

from dataclasses import dataclass
from math import ceil

from app.providers.observations import RouteObservation
from app.schemas.base import Fact
from app.schemas.claim import ExtractedClaim


@dataclass(frozen=True)
class CommuteResult:
    fact: Fact
    reason: str
    estimate_minutes: int | None = None
    basis: str | None = None


def check_commute(claim: ExtractedClaim, route: RouteObservation | None = None) -> CommuteResult:
    if not claim.origin:
        return CommuteResult("insufficient_info", "MISSING_ORIGIN")
    if not claim.destination:
        return CommuteResult("insufficient_info", "MISSING_DESTINATION")
    if not route or route.status != "ok" or not route.duration_seconds:
        return CommuteResult("needs_check", (route and route.reason) or "ROUTE_UNAVAILABLE")
    minutes = ceil(route.duration_seconds / 60)
    if claim.predicate == "direct" and route.requires_transfer and claim.polarity == "affirm":
        return CommuteResult("conflict", "TRANSFER_REQUIRED", minutes, route.basis)
    # 动态耗时既不能证明原帖，也不足以判定事实冲突。
    return CommuteResult("needs_check", "CHECK_ROUTE", minutes, route.basis)
