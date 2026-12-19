"""预算、行程问答和匿名偏好契约。"""

from datetime import date, datetime
from typing import Any, Literal

from pydantic import Field, field_validator

from .base import M, Nat, Purpose

BudgetCategory = Literal["intercity", "local_transit", "lodging", "meals", "contingency"]


class BudgetItem(M):
    id: str
    category: BudgetCategory
    title: str
    unit_price: Nat
    quantity: Nat
    amount: Nat
    note: str
    removable: bool = True


class BudgetEstimateRequest(M):
    arrival_hub: str | None = "南京南站"
    days: Nat = 1
    needs_lodging: bool = True
    use_youth_station: bool = False
    shuttle_active: bool = True
    purpose: str = "interview"


class BudgetSummary(M):
    total: Nat
    use_youth_station: bool
    saving_with_youth_station: Nat
    by_category: dict[str, int]
    items: list[BudgetItem]
    note: str


class PlanChatMessage(M):
    role: Literal["user", "assistant"]
    content: str


class PlanChatRequest(M):
    message: str = Field(min_length=1, max_length=800)
    plan_context: dict[str, Any]
    history: list[PlanChatMessage] = Field(default_factory=list)
    use_live_llm: bool = True

    @field_validator("message")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("EMPTY_MESSAGE")
        return value


class PlanChatResponse(M):
    reply: str = Field(min_length=1, max_length=200)
    source: Literal["llm", "local"]
    used_memories: list[str]
    suggest_replan: bool


class PreferenceMemoryItem(M):
    memory_id: str
    content: str
    category: str
    weight: float
    updated_at: str


class PreferenceMemoryAddRequest(M):
    content: str = Field(min_length=2, max_length=120)
    category: str = "general"
    weight: float = 6.0


class PreferenceMemoryListResponse(M):
    items: list[PreferenceMemoryItem]
    decay_factor: float
    threshold: float
    top_k: int


class EpisodeInput(M):
    event_date: date
    city: str = Field("南京", min_length=1, max_length=24)
    reusable_lesson: str | None = Field(None, max_length=1000)
    purpose: Purpose = "interview"
    target_company: str | None = Field(None, max_length=48)
    target_role: str | None = Field(None, max_length=32)
    arrival_hub: str | None = Field(None, max_length=160)
    estimated_budget: int = Field(0, strict=True, ge=0, le=10_000_000)


class EpisodeReceipt(EpisodeInput):
    reusable_lesson: str = Field(min_length=1, max_length=140)
    episode_id: str
    month_key: str
    summary_note: str
    created_at: datetime


class RecalledMemory(M):
    episode_id: str
    episode_status: str = "planned"
    applied_adjustment: str
    month_key: str
    city: str
    event_date: str
    purpose: Purpose
    target_company: str | None
    target_role: str | None
    match_reason: str
    reusable_lesson: str = Field(min_length=1, max_length=140)


class MonthlyRecap(M):
    month: str
    visit_count: int
    companies: list[str]
    roles: list[str]
    purposes: list[Purpose]
    total_budget: int
    highlight: str


class TimelineSummary(M):
    total_visits: int
    months_covered: int
    monthly_recaps: list[MonthlyRecap]
    top_preferences: list[str]
    overall_summary: str
    next_month_advice: list[str] = Field(min_length=3, max_length=3)
