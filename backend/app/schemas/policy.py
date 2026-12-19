"""政策、交通、指南规则库契约，严格匹配种子 JSON。"""

from datetime import date
from typing import Annotated, Literal as L

from pydantic import Field as F, HttpUrl, StrictBool

from .base import M, Pos, Purpose

MonthDay = Annotated[str, F(pattern=r"^(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")]
Clock = Annotated[str, F(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]


class Source(M):
    kind: L["official", "editorial"]
    title: str
    url: HttpUrl | None = None
    published_on: date | None = None


class Calendar(M):
    source: str
    off: list[tuple[MonthDay, MonthDay]] = F(default_factory=list)
    makeup: list[MonthDay] = F(default_factory=list)


class RuleCommon(M):
    id: str
    version: Pos
    sources: list[str]
    start: date | None = None
    until: date | None = None
    status: L["documented", "expired", "advice"]
    all_of: list[str]


class PoolData(M):
    type: L["pool"]
    max_apps: Pos
    max_units: Pos
    age: Pos
    grad_years: Pos
    doctoral_branch: L["conditional_exempt_grad_years"]
    entry: str


class HousingData(M):
    type: L["housing"]
    tier: L["A", "B"]
    single: Pos
    annual: Pos
    weight: Pos
    pool: str


class BenefitData(M):
    type: L["benefit"]
    yuan: Pos
    one_off: StrictBool
    audience: str


PolicyData = Annotated[PoolData | HousingData | BenefitData, F(discriminator="type")]


class TransitData(M):
    origin: str
    alight: str
    destination: str
    windows: list[tuple[Clock, Clock]]
    fare_cny: Annotated[float, F(ge=0)]
    trial: StrictBool


class StationData(M):
    type: L["station"]
    items: list[str]


class VisitData(M):
    type: L["visit"]
    items: list[str]


class AreaData(M):
    type: L["area"]
    items: list[str]


class WearData(M):
    type: L["wear"]
    base: dict[Purpose, list[str]]
    cuts: list[Pos]
    layers: list[str]
    rain_pct: Annotated[int, F(strict=True, ge=0, le=100)]
    rain_items: list[str]


GuideData = Annotated[
    StationData | VisitData | AreaData | WearData,
    F(discriminator="type"),
]


class PolicyRule(RuleCommon):
    kind: L["policy"]
    data: PolicyData


class TransitRule(RuleCommon):
    kind: L["transit"]
    data: TransitData


class GuideRule(RuleCommon):
    kind: L["guide"]
    data: GuideData


Rule = Annotated[PolicyRule | TransitRule | GuideRule, F(discriminator="kind")]


class Catalog(M):
    version: str
    checked_on: date
    sources: dict[str, Source]
    calendars: dict[str, Calendar]
    rules: list[Rule]