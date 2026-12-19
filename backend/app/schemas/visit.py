"""来宁行程与个人资格契约。"""

from datetime import date
from typing import Literal as L

from pydantic import AwareDatetime, Field as F, StrictBool, model_validator

from app.cities import CITIES

from .base import M, Flag, Nat, Pos, Purpose, Txt


class Eligibility(M):
    """所有可选字段的 None 均表示未填写，不得默认成 True 或 0。"""

    work: L["job_search", "onboarding", "none"] | None = None
    first_visit: Flag = None
    age_band: L["under35", "at35", "over35"] | None = None
    degree: L["below_college", "college_plus", "doctoral_student"] | None = None
    full_time: Flag = None
    grad: L["not_yet", "within3", "boundary", "over3"] | None = None
    local_school: Flag = None
    graduated_and_left: Flag = None
    family_owns: Flag = None
    family_rents: Flag = None
    family_dorm: Flag = None
    quota_year: Nat | None = None
    applications: Nat | None = None
    used_a: Nat | None = None
    used_b: Nat | None = None


class VisitContext(M):
    city: str = "nanjing"
    purpose: Purpose
    arrival_at: AwareDatetime
    event_at: AwareDatetime
    boarding_at: AwareDatetime | None = None
    destination: L["yunmicheng"] | None = "yunmicheng"
    arrival_hub: Txt | None = None
    needs_lodging: StrictBool
    check_in: date | None = None
    days: Pos | None = None
    tier: L["A", "B"] | None = None
    eligibility: Eligibility = F(default_factory=Eligibility)

    @model_validator(mode="after")
    def ordered(self):
        """无乘车时间允许抵达与活动同时；有乘车时间执行完整顺序约束。"""
        if self.city == "nanjing":
            if not self.destination:
                raise ValueError("INVALID_CONTEXT")
        elif self.city not in CITIES or self.city == "南京" or self.destination is not None:
            raise ValueError("INVALID_CONTEXT")
        if self.boarding_at is None:
            if self.arrival_at > self.event_at:
                raise ValueError("INVALID_TIMELINE")
        elif not (self.arrival_at <= self.boarding_at < self.event_at):
            raise ValueError("INVALID_TIMELINE")
        return self
