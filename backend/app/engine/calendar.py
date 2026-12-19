"""接驳可用性只取决于上车时间、服务期及官方工作日历。"""

from dataclasses import dataclass
from datetime import datetime

from app.schemas.base import Fit
from app.schemas.policy import Catalog

from .rules import SHANGHAI, rule


@dataclass(frozen=True)
class ShuttleResult:
    fit: Fit
    reasons: list[str]
    evidence: list[str]


def check_shuttle(boarding_at: datetime | None, catalog: Catalog) -> ShuttleResult:
    line = rule(catalog, "AI")
    evidence = list(line.sources)
    if boarding_at is None:
        return ShuttleResult("conditional", ["MISSING_BOARDING"], evidence)
    local = boarding_at.astimezone(SHANGHAI)
    day = local.date()
    if line.start and day < line.start:
        return ShuttleResult("not_applicable", ["BEFORE_START"], evidence)
    if line.until and day >= line.until:
        return ShuttleResult("not_applicable", ["SERVICE_EXPIRED"], evidence)

    calendar = catalog.calendars.get(str(day.year))
    md = local.strftime("%m-%d")
    reasons = []
    if calendar:
        evidence.append(calendar.source)
    if not calendar or md in calendar.makeup:
        reasons.append("CHECK_CALENDAR")
    elif day.weekday() >= 5 or any(start <= md <= end for start, end in calendar.off):
        reasons.append("NON_WORKDAY")

    clock = local.strftime("%H:%M")
    if not any(start <= clock < end for start, end in line.data.windows):
        reasons.append("OFF_PEAK")
    if "NON_WORKDAY" in reasons or "OFF_PEAK" in reasons:
        return ShuttleResult("not_applicable", reasons, evidence)
    if reasons:
        return ShuttleResult("conditional", reasons, evidence)
    return ShuttleResult("applicable", ["IN_WINDOW"], evidence)
