"""全领域共享的严格模型与标量类型。"""

from typing import Annotated, Literal as L

from pydantic import BaseModel, ConfigDict, Field as F, StrictBool


class M(BaseModel):
    """禁止客户端注入未声明字段及非有限浮点数。"""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


Nat = Annotated[int, F(strict=True, ge=0)]
Pos = Annotated[int, F(strict=True, gt=0)]
Txt = Annotated[str, F(min_length=1, max_length=160)]
Flag = StrictBool | None

Purpose = L["interview", "hackathon", "conference", "exam"]
Venue = L["yunmicheng", "nanjing_south", "tianlongsi"]
Kind = L[
    "housing_policy",
    "subsidy_policy",
    "shuttle_transit",
    "commute_estimate",
    "ad_lead",
    "subjective_tip",
    "venue_env",
]
Fact = L["verified", "needs_check", "conflict", "expired", "insufficient_info"]
Fit = L["applicable", "not_applicable", "conditional", "unknown"]
Ad = L["none", "suspected_ad", "off_platform_lead"]
Light = L["green", "yellow", "red"]
