"""独立重算与编排共用的路线契约，不扩展计划会话。"""

from typing import Literal

from pydantic import AwareDatetime, Field, StrictBool, model_validator

from .base import M, Nat, Pos, Txt


class RoutePlanInput(M):
    arrival_hub: Txt | None = None
    event_at: AwareDatetime
    boarding_at: AwareDatetime | None = None
    destination: Literal["yunmicheng", "云密城", "软件谷云密城", "软件谷 · 云密城"] = "yunmicheng"

    @model_validator(mode="after")
    def ordered(self):
        if self.boarding_at is not None and self.boarding_at >= self.event_at:
            raise ValueError("INVALID_TIMELINE")
        return self


class Station(M):
    id: str
    name: str
    kind: Literal["hub", "metro", "transfer", "shuttle_stop", "destination"]
    line: str
    km_from_start: float = Field(ge=0)
    km_to_dest: float = Field(ge=0)
    lat: float
    lng: float
    exit_hint: str
    note: str


class RouteLeg(M):
    from_name: str
    to_name: str
    mode: Literal["metro", "shuttle", "walk"]
    distance_km: float = Field(gt=0)
    duration_min: Pos
    fare_cny: Nat


class RoutePlan(M):
    origin_hub: str
    destination: str
    total_distance_km: float | None = Field(gt=0)
    service_radius_km: float | None = Field(gt=0)
    estimated_minutes: Pos | None
    estimated_fare_cny: Nat | None
    shuttle_active: StrictBool
    shuttle_status_label: str
    shuttle_window_hint: str
    metro_line: str
    stations: list[Station]
    legs: list[RouteLeg]
