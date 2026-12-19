"""首次提取、内存重算与异步外部增强分开执行。"""

import asyncio

import httpx
from fastapi import APIRouter, Request

from app.cities import coverage_notice
from app.engine.cards import build_cards
from app.engine.export import export_card
from app.engine.extract import extract_claims
from app.engine.rules import SHANGHAI
from app.engine.verify import Routes, verify_claims
from app.errors import ServiceError
from app.privacy.redaction import mask_pii
from app.providers.observations import RouteObservation, WeatherObservation
from app.providers.webhook import deliver
from app.schemas.api import EnrichInput, PushInput, PushResponse, RecalculateInput
from app.schemas.cards import ActionCardBundle, Card, PlanResponse, RefreshFeature
from app.schemas.claim import RawPostInput
from app.schemas.verdict import ProviderBundle, ProviderName
from app.schemas.visit import VisitContext
from app.sessions.plan_store import PlanSession

router = APIRouter(prefix="/plan")
FEATURES: tuple[RefreshFeature, ...] = ("route", "weather")
FAILURES = {"unavailable", "degraded", "disabled"}


def local_context(context: VisitContext) -> VisitContext:
    updates = {
        key: instant.astimezone(SHANGHAI)
        for key in ("arrival_at", "event_at", "boarding_at")
        if (instant := getattr(context, key)) is not None
    }
    if context.arrival_hub:
        updates["arrival_hub"] = mask_pii(context.arrival_hub)
    return context.model_copy(update=updates)


def render(plan: PlanSession, *, routes: Routes | None = None,
           route_status: ProviderName = "refresh_required",
           weather: WeatherObservation = WeatherObservation(status="refresh_required"),
           invocations: int = 0, reused: bool = True) -> PlanResponse:
    if plan.context.city != "nanjing":
        cards = ActionCardBundle()
        cards.interview_day.travel.append(Card(
            id="travel", code="CITY_UNSUPPORTED", title="请按邀请函核对地点",
            detail=coverage_notice(plan.context.city) + "请向邀请方确认入口，出发前查询当地交通和天气。"))
        return PlanResponse(plan_ref=plan.plan_ref, revision=plan.revision, ruleset_version=plan.ruleset_version,
                            cards=cards, providers=ProviderBundle(llm=plan.llm_status), coverage="none",
                            status="partial", extraction_invocations=invocations, llm_reused=reused)
    verdicts = verify_claims(plan.claims, plan.context, plan.catalog, routes)
    cards = build_cards(plan.context, plan.catalog, plan.claims, verdicts,
                        routes=routes, weather=weather)
    providers = ProviderBundle(llm=plan.llm_status, route=route_status, weather=weather.status)
    refresh = [feature for feature in FEATURES if getattr(providers, feature) == "refresh_required"]
    partial = plan.coverage == "partial" or any(p in FAILURES for p in providers.model_dump().values())
    return PlanResponse(
        plan_ref=plan.plan_ref, revision=plan.revision, ruleset_version=plan.ruleset_version,
        claims=plan.claims, verdicts=verdicts, cards=cards, providers=providers,
        coverage=plan.coverage, status="partial" if partial else "ok",
        extraction_invocations=invocations, llm_reused=reused, refresh_required=refresh,
    )


@router.post("/verify-and-build")
async def verify_and_build(body: RawPostInput, request: Request) -> PlanResponse:
    state = request.app.state
    catalog = state.catalogs.get_active_catalog()
    text = body.raw_post_text or ""
    result = await extract_claims(text, body.allow_remote_extract and bool(text.strip()), state.llm)
    if result.llm_status != "not_requested":
        state.last_probes.llm = result.llm_status
    plan = state.plans.create(request.state.owner_session, catalog, local_context(body.context),
                              result.claims, result.coverage, result.llm_status)
    # 首屏不等待地图服务。配置高德后由客户端按 refresh_required 独立请求增强。
    status = "refresh_required" if state.settings.amap_api_key else "disabled"
    weather_status = "refresh_required" if state.settings.open_meteo_enabled else status
    return render(plan, route_status=status, weather=WeatherObservation(status=weather_status),
                  invocations=result.invocations, reused=False)


@router.post("/recalculate")
async def recalculate(body: RecalculateInput, request: Request) -> PlanResponse:
    plan = request.app.state.plans.advance(body.plan_ref, request.state.owner_session,
                                           body.base_revision, local_context(body.context))
    return render(plan)


@router.post("/push")
async def push(body: PushInput, request: Request) -> PushResponse:
    plan = request.app.state.plans.get(body.plan_ref, request.state.owner_session)
    markdown, calendar = export_card(plan, plan.latest_cards or render(plan).cards)
    if body.channel == "markdown_preview":
        delivered, message = False, "已生成赴面卡和日历预览，未对外发送。"
    else:
        url = body.webhook_url.get_secret_value() if body.webhook_url else None
        delivered = await deliver(body.channel, url, markdown)
        message = "机器人已确认接收赴面卡。" if delivered else "未收到成功回执，请核对机器人配置或稍后重试。"
    return PushResponse(delivered=delivered, channel=body.channel, message=message,
                        markdown_card=markdown, ics_content=calendar)


async def _query_weather(state, plan: PlanSession) -> WeatherObservation:
    try:
        return await state.weather.forecast(plan.context.event_at)
    except (TimeoutError, httpx.HTTPError):
        return WeatherObservation(status="unavailable", reason="WEATHER_UNAVAILABLE")


async def query_route(state, origin: str, destination: str) -> RouteObservation:
    try:
        async with asyncio.timeout(5):
            return await state.route.route(origin, destination)
    except (TimeoutError, httpx.HTTPError):
        return RouteObservation(status="unavailable", reason="ROUTE_UNAVAILABLE")


async def _query_routes(state, plan: PlanSession) -> tuple[Routes, ProviderName]:
    # 个人路线与原帖路线独立选取。绝不把个人抵达点补入缺少起点的断言。
    pairs = {(c.origin, c.destination) for c in plan.claims
             if c.kind == "commute_estimate" and c.origin and c.destination}
    if plan.context.arrival_hub:
        pairs.add((plan.context.arrival_hub, "云密城"))
    if not pairs:
        return {}, "not_requested"
    results = await asyncio.gather(*(query_route(state, *pair) for pair in pairs))
    statuses = {r.status for r in results}
    status = statuses.pop() if len(statuses) == 1 else "degraded"
    return dict(zip(pairs, results, strict=True)), status


@router.post("/enrich")
async def enrich(body: EnrichInput, request: Request) -> PlanResponse:
    state = request.app.state
    owner = request.state.owner_session
    plan = state.plans.get(body.plan_ref, owner, body.revision)
    if plan.context != local_context(body.context):
        raise ServiceError("REVISION_CONFLICT", "context")
    if plan.context.city != "nanjing":
        return render(plan)
    async with asyncio.TaskGroup() as tasks:
        route_task = tasks.create_task(_query_routes(state, plan)) if "route" in body.features else None
        weather_task = tasks.create_task(_query_weather(state, plan)) if "weather" in body.features else None
    # 等待外部服务期间可能发生了重算、会话过期或淘汰。
    state.plans.get(body.plan_ref, owner, body.revision)
    routes, status = route_task.result() if route_task else ({}, "not_requested")
    weather = weather_task.result() if weather_task else WeatherObservation()
    if status != "not_requested":
        state.last_probes.route = status
    if weather.status != "not_requested":
        state.last_probes.weather = weather.status
    result = render(plan, routes=routes, route_status=status, weather=weather)
    state.plans.remember_cards(plan, result)
    return result
