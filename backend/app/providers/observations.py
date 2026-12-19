"""只向规则层传递必要的观测值，不保留供应商响应。"""

from dataclasses import dataclass
from typing import Literal

from app.schemas.verdict import ProviderName


@dataclass(frozen=True)
class RouteObservation:
    status: ProviderName = "not_requested"
    duration_seconds: int | None = None
    requires_transfer: bool | None = None
    reason: str | None = None
    basis: Literal["provider_estimate", "field_observation"] = "provider_estimate"


@dataclass(frozen=True)
class WeatherObservation:
    status: ProviderName = "not_requested"
    apparent_temperature: float | None = None
    air_temperature: float | None = None
    precipitation_probability: float | None = None
    description: str | None = None
    reason: str | None = None
