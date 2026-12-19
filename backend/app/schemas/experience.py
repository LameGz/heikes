"""现场经验、本人回执与实拍元数据契约。"""

from datetime import date
from typing import Literal as L

from pydantic import AwareDatetime, Field as F, StrictBool

from .base import M, Venue


class ExperienceInput(M):
    venue: Venue
    observed_on: date
    text: str = F(min_length=5, max_length=500)
    consent: StrictBool


class ExperienceRateRequest(M):
    episode_id: str | None = F(None, max_length=128)
    venue: Venue
    target_type: L["post", "shuttle", "food", "lodging"]
    target_id: str = F(min_length=1, max_length=160)
    vote: L["helpful", "outdated_or_pitfall"]
    comment: str | None = F(None, max_length=500)
    consent: StrictBool


RatingInput = ExperienceRateRequest


class RatingReceipt(M):
    rating_id: str
    status: L["pending_review"] = "pending_review"
    message: str = "感谢评判！你的反馈已进入核验队列，审核后将帮助下一位来宁伙伴。"


class PublicExperience(M):
    id: str
    venue: Venue
    observed_on: date
    safe_text: str
    reviewed_at: str


class ExperienceReceipt(M):
    submission_id: str
    status: L["pending_review", "verified", "rejected"]
    publicly_visible: StrictBool


class ExperienceListResponse(M):
    items: list[PublicExperience] = F(default_factory=list)
    my_submissions: list[ExperienceReceipt] = F(default_factory=list)


class Scene(M):
    id: str
    venue: L["yunmicheng"]
    spot: str
    asset_path: str
    shot_at: AwareDatetime
    credit: str
    published_at: AwareDatetime


class StationGuide(M):
    title: str
    items: list[str]
    evidence: list[str] = F(default_factory=list)


class SceneResponse(M):
    scenes: list[Scene] = F(default_factory=list)
    scene_status: L["collected", "not_collected"]
    south_station: StationGuide
