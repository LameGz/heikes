"""单进程事件循环内同步访问，保存脱敏断言和创建时的规则快照。"""

import secrets
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from time import monotonic
from typing import Literal

from app.errors import ServiceError
from app.schemas.cards import ActionCardBundle, PlanResponse
from app.schemas.claim import ExtractedClaim
from app.schemas.policy import Catalog
from app.schemas.verdict import ProviderName
from app.schemas.visit import VisitContext

MAX_SESSIONS = 1000
TTL_SECONDS = 30 * 60


@dataclass(frozen=True)
class PlanSession:
    plan_ref: str
    owner_session: str
    expires_at: float
    catalog: Catalog
    context: VisitContext
    claims: list[ExtractedClaim]
    coverage: Literal["complete", "partial", "none"]
    llm_status: ProviderName
    revision: int = 1
    export_uid: str = field(default_factory=lambda: secrets.token_hex(16))
    latest_cards: ActionCardBundle | None = None
    episode_id: str | None = None
    general_confirmed: bool = False
    hotel_self_booked: bool = False

    @property
    def ruleset_version(self) -> str:
        return self.catalog.version


class PlanStore:
    def __init__(self, ttl_seconds: int = TTL_SECONDS, max_sessions: int = MAX_SESSIONS,
                 clock: Callable[[], float] = monotonic):
        self.ttl_seconds = ttl_seconds
        self.max_sessions = max_sessions
        self.clock = clock
        self._plans: OrderedDict[str, PlanSession] = OrderedDict()
        # 过期后只短暂保留引用与归属，使原会话能区分 410 和 404。
        self._expired: OrderedDict[str, tuple[str, float]] = OrderedDict()

    def purge(self) -> None:
        now = self.clock()
        for ref, plan in list(self._plans.items()):
            if plan.expires_at <= now:
                del self._plans[ref]
                self._expired[ref] = (plan.owner_session, now + TTL_SECONDS)
        while self._expired:
            _, deadline = next(iter(self._expired.values()))
            if len(self._expired) <= self.max_sessions and deadline > now:
                break
            self._expired.popitem(last=False)

    def create(self, owner_session: str, catalog: Catalog, context: VisitContext,
               claims: list[ExtractedClaim], coverage: str, llm_status: ProviderName) -> PlanSession:
        self.purge()
        plan = PlanSession(secrets.token_hex(24), owner_session, self.clock() + self.ttl_seconds,
                           catalog, context, claims, coverage, llm_status)
        if len(self._plans) >= self.max_sessions:
            self._plans.popitem(last=False)
        self._plans[plan.plan_ref] = plan
        return plan

    def get(self, ref: str, owner_session: str, revision: int | None = None) -> PlanSession:
        self.purge()
        plan = self._plans.get(ref)
        if plan is None or plan.owner_session != owner_session:
            if ref in self._expired and self._expired[ref][0] == owner_session:
                raise ServiceError("PLAN_EXPIRED")
            raise ServiceError("PLAN_NOT_FOUND")
        if revision is not None and revision != plan.revision:
            raise ServiceError("REVISION_CONFLICT")
        self._plans.move_to_end(ref)
        return plan

    def remember_cards(self, plan: PlanSession, result: PlanResponse) -> None:
        """只为导出保留本版本卡片，异步请求返回时再次检查归属和版本。"""
        current = self.get(plan.plan_ref, plan.owner_session, plan.revision)
        cards = result.cards
        previous = current.latest_cards
        if previous and result.providers.weather == "not_requested":
            cards = cards.model_copy(update={"interview_day": cards.interview_day.model_copy(
                update={"wear": previous.interview_day.wear})})
        if previous and result.providers.route == "not_requested":
            cards = cards.model_copy(update={"on_arrival": cards.on_arrival.model_copy(
                update={"travel": previous.on_arrival.travel})})
        self._plans[plan.plan_ref] = replace(current, latest_cards=cards, llm_status=result.providers.llm)

    def bind_episode(self, plan: PlanSession, episode_id: str, *, general_confirmed: bool, hotel_self_booked: bool):
        current = self.get(plan.plan_ref, plan.owner_session, plan.revision)
        self._plans[plan.plan_ref] = replace(current, episode_id=episode_id, general_confirmed=general_confirmed,
                                             hotel_self_booked=hotel_self_booked)

    def episode_plan(self, owner: str, episode_id: str) -> PlanSession | None:
        """短答沿用同一行程的时间和住宿信息，只在原有计划的有效期内保留。"""
        self.purge()
        return max((p for p in self._plans.values() if p.owner_session == owner and p.episode_id == episode_id),
                   key=lambda p: p.expires_at, default=None)

    def advance(self, ref: str, owner_session: str, revision: int, context: VisitContext) -> PlanSession:
        current = self.get(ref, owner_session, revision)
        updated = replace(current, revision=revision + 1, context=context, latest_cards=None)
        self._plans[ref] = updated
        return updated
