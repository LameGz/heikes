"""单次请求的有向状态图。各并行分支只写自己的字段，汇合后才核验、总结和持久化。"""

import asyncio
from datetime import datetime
from operator import add
from time import perf_counter
from typing import Annotated, TypedDict

import httpx
from starlette.datastructures import State

from app.api.plan import local_context, query_route, render
from app.cities import coverage_notice
from app.engine.advice import hotel_advice, local_highlights
from app.engine.budget import estimate_visit_budget
from app.engine.companies import DIRECTORY
from app.engine.extract import ExtractionResult, extract_claims
from app.engine.intent import clarification_for, route_intent
from app.engine.kg_context import VisitKG, build_visit_kg, supplement_sources
from app.engine.outfit import weather_wear
from app.engine.role_prep import build_role_prep_brief
from app.engine.rules import SHANGHAI, rule
from app.engine.summary import synthesize_hybrid_summary
from app.engine.transit_graph import build_route_plan
from app.engine.verify import Routes
from app.mcp.company_intel import FOCUS, directory_intel
from app.memory.episodes import EpisodeKnowledge, PREPARATION, routing_history
from app.memory.port import MemoryPort, SqliteMemoryAdapter
from app.memory.preferences import safe_memory_fields
from app.privacy.redaction import mask_pii
from app.providers.weather import event_observation
from app.router.partitioner import partition_utterance
from app.schemas.cards import PlanResponse
from app.schemas.companion import BudgetEstimateRequest, BudgetSummary, EpisodeInput, RecalledMemory
from app.schemas.intent import (
    AdviceTier, ClarificationPrompt, ShuttleAdvice,
    CommunityPost, CompanyIntel, HotelPolicyAdvice, Intent, LocalHighlights, OrchestrateInput,
    OrchestrateResponse, RolePrepBrief, RoutingStep, WeatherSnapshot, WebSearchResult,
)
from app.schemas.policy import Catalog
from app.schemas.route import RoutePlan
from app.schemas.verdict import ProviderName
from app.sessions.plan_store import PlanSession

try:
    from langgraph.graph import END, START, StateGraph
    from langsmith import tracing_context
except ModuleNotFoundError as exc:
    if exc.name != "langgraph":
        raise
    StateGraph = None


class VisitGraphState(TypedDict, total=False):
    services: State
    owner: str
    body: OrchestrateInput
    intent: Intent
    clarification: ClarificationPrompt | None
    episode_id: str
    general_confirmed: bool
    no_save: bool
    recalled_memories: list[RecalledMemory]
    preferences: list[str]
    role_prep_brief: RolePrepBrief | None
    catalog: Catalog
    advice: HotelPolicyAdvice
    weather: WeatherSnapshot
    routes: Routes
    route_status: ProviderName
    highlights: LocalHighlights
    company: CompanyIntel
    web_intel: list[WebSearchResult]
    posts: list[CommunityPost]
    combined: str
    extracted: ExtractionResult
    session: PlanSession
    plan: PlanResponse
    route_plan: RoutePlan
    kg: VisitKG
    summary: str
    intent_step: RoutingStep
    policy_step: RoutingStep
    weather_step: RoutingStep
    map_step: RoutingStep
    community_step: RoutingStep
    company_step: RoutingStep
    summary_step: RoutingStep
    graph_nodes: Annotated[list[str], add]


def _step(name, label, started, status, detail) -> RoutingStep:
    return RoutingStep(step=name, label=label, status=status, detail=detail,
                       duration_ms=round(1000 * (perf_counter() - started), 3))


def _memory(services: State) -> MemoryPort:
    mem = getattr(services, "memory", None)
    return mem if mem is not None else SqliteMemoryAdapter(services.db)


async def intent_router_node(state: VisitGraphState):
    started = perf_counter()
    body, services = state["body"], state["services"]
    owner = state["owner"]
    part = partition_utterance(body.user_message, body.custom_post_text)
    no_save = (
        "no_save" in part.control_flags
        or "no_memory_learn" in part.control_flags
        or part.is_hypothetical
        or part.for_other_person
    )
    current, history = routing_history(owner, episode_id=body.episode_id, db=services.db)
    previous = services.plans.episode_plan(owner, body.episode_id) if current and body.episode_id else None
    # 严禁将原始用户输入直接传给外部语义检索；此处仅做本地高权偏好只读召回
    preferences = [m.content for m in _memory(services).recall_preferences(owner)]
    intent = await route_intent(body, services.llm, services.demo.context, datetime.now(SHANGHAI).date(),
                                current=current, history=history,
                                previous_context=previous.context if previous else None,
                                previous_booking=previous.hotel_self_booked if previous else False)
    ctx = local_context(intent.context)
    intent.context, intent.arrival_hub = ctx, ctx.arrival_hub
    remote = intent.source == "llm"
    first = _step("intent_router", "识别行程", started, "ok" if remote or not body.use_live_llm else "degraded",
                  "模型解析，本地校正日期和时间顺序。" if remote else "使用本地中文规则解析行程。")
    confirmed = not intent.city_supported and (
        "继续通用准备" in body.user_message or
        bool(previous and previous.general_confirmed and previous.context.city == intent.requested_city))
    choices = [row for row in history if row["event_date"] <= ctx.event_at.date().isoformat()]
    choices.sort(key=lambda row: row["episode_status"] != "completed_feedback")
    prompt = clarification_for(intent, choices, preferences, general_confirmed=confirmed)
    return {"intent": intent, "catalog": services.catalogs.get_active_catalog(), "intent_step": first,
            "preferences": preferences, "clarification": prompt, "general_confirmed": confirmed,
            "no_save": no_save}


async def memory_recall_node(state: VisitGraphState):
    intent, owner = state["intent"], state["owner"]
    episodes = _memory(state["services"]).recall_episodes(
        owner, event_date=intent.context.event_at.date(), purpose=intent.purpose,
        target_company=intent.target_company, target_role=intent.target_role,
        city=intent.requested_city, exclude_episode_id=state["body"].episode_id,
    )
    return {"recalled_memories": episodes}


def route_edges(state: VisitGraphState) -> list[str]:
    intent = state["intent"]
    if not intent.city_supported:
        branches = ["general_visit_node"]
        if state["body"].auto_fetch_community and (intent.purpose == "interview" or intent.target_company):
            branches.append("tinyfish_search_node")
        return branches
    branches = ["weather_node", "policy_node", "map_route_node"]
    if intent.purpose == "interview" or intent.target_company:
        branches.append("company_intel_node")
    wants_guide = (intent.asks_food or intent.needs_lodging or intent.asks_community
                   or any(word in state["body"].user_message for word in ("接驳", "班车", "交通", "吃饭")))
    if state["body"].auto_fetch_community and (
        intent.purpose in ("interview", "exam") or intent.target_company or intent.target_role or wants_guide
    ):
        branches.append("tinyfish_search_node")
    branches.append("community_verify_node")
    return branches


async def general_visit_node(state: VisitGraphState):
    """非南京行程保留通用准备和面经，不能拿南京的样本、规则、天气或地理数据填空。"""
    started = perf_counter()
    intent = state["intent"]
    city = intent.requested_city
    notice = coverage_notice(city)
    tiers = [
        ("核对当地政策", "以当地官方渠道公布的申请条件和时效为准。"),
        ("确认报销范围", "向邀请方确认能否报销、费用上限与凭证要求。"),
        ("核对住宿位置", "按邀请函地址核对通勤时间和退订期限。"),
    ]
    advice = HotelPolicyAdvice(summary=notice, tiers=[
        AdviceTier(title=title, detail=detail, evidence=[], sources=[]) for title, detail in tiers])
    highlights = LocalHighlights(
        reputation="个人经历仅供参考，具体安排请向邀请方确认。",
        food=["向邀请方确认现场是否供餐。"], lodging=[tiers[-1][1]],
        shuttle=ShuttleAdvice(fit="unknown", detail=notice, evidence=[]), disclaimer=notice)
    route = RoutePlan(origin_hub="", destination=city, total_distance_km=None, service_radius_km=None,
                      estimated_minutes=None, estimated_fare_cny=None, shuttle_active=False,
                      shuttle_status_label=notice, shuttle_window_hint="", metro_line="", stations=[], legs=[])
    company = CompanyIntel(
        company_name=intent.target_company or "通用面试准备", detected_from_query=bool(intent.target_company),
        industry="待核实", park_location="以邀请函为准", distance_to_yunmicheng_km=None,
        interview_focus=FOCUS.copy(), reputation_notes=[], gate_tips="请向邀请方确认访客入口。",
        source_mode="general_guidance", sources=[], disclaimer="未核实当地办公地点和面试流程。")
    return {"advice": advice, "highlights": highlights, "route_plan": route, "company": company,
            "routes": {}, "route_status": "not_requested", "weather": WeatherSnapshot(),
            "posts": [], "combined": mask_pii(state["body"].custom_post_text or ""),
            "extracted": ExtractionResult([], "none", "not_requested", 0),
            "community_step": _step("community_mcp", "本地服务覆盖范围", started, "unavailable", notice)}


async def policy_node(state: VisitGraphState):
    started = perf_counter()
    advice = hotel_advice(state["intent"].context, state["catalog"])
    step = _step("policy_engine", "住宿政策", started, "ok", "已核对驿站资格、补贴时效与自订酒店边界。")
    return {"advice": advice, "policy_step": step}


async def weather_node(state: VisitGraphState):
    started = perf_counter()
    try:
        result = await state["services"].weather.snapshot(state["intent"].context.event_at)
    except (TimeoutError, httpx.HTTPError):
        result = WeatherSnapshot()
    if result.status in ("disabled", "unavailable"):
        status, detail = "unavailable", "天气未启用或暂时不可用，出发前请复查。"
    else:
        status = result.status
        if result.source == "amap":
            detail = "高德提供活动日预报，未提供实时体感。"
        elif result.event is None:
            source = "wttr.in" if result.source == "wttr" else "Open-Meteo"
            detail = f"{source} 已返回当前天气，活动时段暂无预报，请临行复查。"
        else:
            detail = "Open-Meteo 返回软件谷当前天气和活动时段预报。"
    return {"weather": result, "weather_step": _step("weather_mcp", "软件谷天气", started, status, detail)}


async def map_route_node(state: VisitGraphState):
    ctx, catalog = state["intent"].context, state["catalog"]
    started = perf_counter()
    highlights = local_highlights(ctx, catalog)
    routes = {}
    status = "not_requested"
    if ctx.arrival_hub:
        pair = (ctx.arrival_hub, "云密城")
        observation = await query_route(state["services"], *pair)
        routes[pair] = observation
        status = observation.status
    if status == "ok":
        detail = "高德常规公交估时与本地接驳规则已分别核对。"
    else:
        detail = "按本地运营公告和工作日历核对接驳，未获取实时路线。"
    step = _step("map_mcp", "交通与周边", started, "ok" if status == "ok" else "degraded", detail)
    return {"routes": routes, "route_status": status, "highlights": highlights, "map_step": step}


async def company_intel_node(state: VisitGraphState):
    intent, provider = state["intent"], state["services"].company_intel
    started = perf_counter()
    company = await provider.fetch(intent.target_company)
    live = company.source_mode == "company_mcp_live"
    fallback = bool(intent.target_company and provider.endpoint and not live)
    if live:
        detail = "已获取带公开来源的目标企业信息。"
    elif not intent.target_company:
        detail = "未指定企业，提供云密城通用面试指引。"
    else:
        detail = "使用软件谷公开档案。" if company.sources else "未收录该企业，使用通用核查清单。"
        if fallback:
            detail = "企业 MCP 未返回可核实的同名资料，" + detail
    step = _step("company_intel", "目标企业与面试准备", started, "degraded" if fallback else "ok", detail)
    return {"company": company, "company_step": step}


async def tinyfish_search_node(state: VisitGraphState):
    return {"web_intel": await state["services"].tinyfish.search(state["intent"])}


async def community_verify_node(state: VisitGraphState):
    body, intent, services = state["body"], state["intent"], state["services"]
    started = perf_counter()
    posts = await services.community.fetch(intent) if body.auto_fetch_community else []
    parts = [f"【{p.platform} · {p.label}】\n{p.text}" for p in posts]
    if body.custom_post_text:
        parts.append(body.custom_post_text)
    combined = mask_pii("\n\n".join(parts))
    # 两个模型阶段均不接触帖子。本地提取与网页展示使用相同的码点序列。
    extracted = await extract_claims(combined, False, services.llm)
    live = sum(p.source_mode == "xhs_mcp_live" for p in posts)
    fallback = len(posts) - live
    missing = set()
    if not body.auto_fetch_community:
        detail = "按要求关闭自动取帖，仅核验手动粘贴内容。"
    else:
        platforms = {p.platform for p in posts if p.source_mode == "xhs_mcp_live"}
        missing = {a.platform for a in services.community.adapters} - platforms
        detail = f"实时 {live} 条，脱敏示范样本 {fallback} 条。"
        if missing:
            detail += "、".join(sorted(missing)) + "未返回可用帖子。"
    detail += f"本地提取 {len(extracted.claims)} 条断言。"
    step = _step("community_mcp", "社区经验核验", started, "degraded" if fallback or missing else "ok", detail)
    return {"posts": posts, "combined": combined, "extracted": extracted, "community_step": step}


async def kg_context_node(state: VisitGraphState):
    started = perf_counter()
    services, body, intent = state["services"], state["body"], state["intent"]
    extracted, catalog, weather = state["extracted"], state["catalog"], state["weather"]
    llm_status = ("not_requested" if not body.use_live_llm else "disabled" if not services.llm.enabled
                  else "ok" if intent.source == "llm" else "degraded")
    session = services.plans.create(state["owner"], catalog, intent.context, extracted.claims,
                                    extracted.coverage, llm_status)
    plan = render(session, routes=state["routes"], route_status=state["route_status"],
                  weather=event_observation(weather), reused=False)
    step = state["community_step"].model_copy()
    step.duration_ms = round(step.duration_ms + 1000 * (perf_counter() - started), 3)
    shuttle_active = plan.cards.interview_day.travel[0].code == "SHUTTLE_CANDIDATE"
    route = build_route_plan(intent.arrival_hub, shuttle_active, catalog) if intent.city_supported else state["route_plan"]
    web = state.get("web_intel", [])
    company = supplement_sources(state.get("company") or directory_intel(None), web)
    brief = build_role_prep_brief(intent, company, web)
    kg = build_visit_kg(intent, company, route, weather, state["advice"], plan, web,
                        role_prep_brief=brief, recalled_memories=state["recalled_memories"],
                        preferences=state["preferences"])
    return {"session": session, "plan": plan, "community_step": step, "route_plan": route,
            "company": company, "kg": kg, "role_prep_brief": brief}


async def hybrid_summary_node(state: VisitGraphState):
    started = perf_counter()
    services, plan, use_live = state["services"], state["plan"], state["body"].use_live_llm
    summary, used_model = await synthesize_hybrid_summary(
        state["intent"], plan, state["weather"], state["catalog"], services.llm, use_live,
        prompt_context=state["kg"].prompt_context, company=state["company"],
        role_prep_brief=state["role_prep_brief"], recalled_memories=state["recalled_memories"],
        preferences=state["preferences"], guide_tips=state["kg"].guide_tips,
    )
    final = _step("hybrid_summary", "综合建议", started, "ok" if used_model or not use_live else "degraded",
                  "模型从已核验的表述中组合建议。" if used_model else "依据核验结果本地生成建议。")
    if use_live and services.llm.enabled and not used_model:
        plan.providers.llm, plan.status = "degraded", "partial"
    services.plans.remember_cards(state["session"], plan)
    services.last_probes = plan.providers.model_copy()
    return {"summary": summary, "summary_step": final, "plan": plan}


def _visit_lesson(state: VisitGraphState, budget: BudgetSummary | None) -> str:
    """只摘本次结构化结果和本地建议，不复制用户原话、历史经验、网页或模型输出。"""
    intent, brief = state["intent"], state["role_prep_brief"]
    prep = PREPARATION[intent.purpose].rstrip("。")
    if brief:
        company = intent.target_company or ""
        known = company if company.casefold() in DIRECTORY else ""
        prep = f"{known}{intent.target_role or ''}面试可{brief.prep_methods[0]}"
    if budget is None:
        return prep + "。按邀请函核对地址和访客入口。"
    wear = rule(state["catalog"], "WEAR").data
    clothing, rainy = weather_wear(wear, event_observation(state["weather"]))
    if "℃" in clothing:
        clothing = "当时预报" + clothing
    else:
        clothing = "临行复查天气，按体感分层穿搭"
    if rainy:
        clothing += "，带雨具"
    ride = ("天隆寺接驳先核班次，备好公交路线" if state["route_plan"].shuttle_active
            else "天隆寺接驳时段不匹配时改乘公交")
    costs = {item.id: item.unit_price for item in budget.items}
    meals = f"简餐按{costs['meals']}元/天估算"
    if "lodging" in costs:
        meals += f"，住宿预留{costs['lodging']}元/晚"
    return "；".join((prep, clothing, ride, meals, "预算不预扣补贴")) + "。"


async def memory_episode_node(state: VisitGraphState):
    if state.get("no_save"):
        return {"episode_id": state["body"].episode_id or ""}
    intent = state["intent"]
    ctx = intent.context
    budget = estimate_visit_budget(BudgetEstimateRequest(
        arrival_hub=ctx.arrival_hub, days=ctx.days or 1, needs_lodging=ctx.needs_lodging,
        shuttle_active=state["route_plan"].shuttle_active, purpose=ctx.purpose,
    )) if intent.city_supported else None
    entry = EpisodeInput(event_date=ctx.event_at.date(), purpose=ctx.purpose, target_company=intent.target_company,
                         city=intent.requested_city, target_role=intent.target_role, arrival_hub=ctx.arrival_hub,
                         estimated_budget=budget.total if budget else 0,
                         reusable_lesson=_visit_lesson(state, budget))
    brief, highlights = state["role_prep_brief"], state["highlights"]
    sources = (brief.sources if brief else []) or state["company"].sources
    knowledge = EpisodeKnowledge(
        prep_methods=brief.prep_methods[:4] if brief else [PREPARATION[ctx.purpose]],
        top_sources=[item for item in sources if safe_memory_fields(item.title)][:3],
        food_tip=highlights.food[0] if highlights.food else "",
        lodging_tip=highlights.lodging[0] if highlights.lodging else "",
    )
    prompt = state["clarification"]
    draft = prompt is not None and prompt.missing_slot in ("city", "company")
    receipt = _memory(state["services"]).record_episode(
        state["owner"], entry, episode_id=state["body"].episode_id,
        episode_status="draft" if draft else "planned", knowledge=knowledge,
    )
    if receipt is None:
        return {"episode_id": state["body"].episode_id or ""}
    state["services"].plans.bind_episode(state["session"], receipt.episode_id,
                                         general_confirmed=state["general_confirmed"],
                                         hotel_self_booked=intent.hotel_self_booked)
    return {"episode_id": receipt.episode_id}


BRANCHES = (weather_node, policy_node, map_route_node, company_intel_node, tinyfish_search_node,
            community_verify_node, general_visit_node)
TAIL = (kg_context_node, hybrid_summary_node, memory_episode_node)
NODES = {"intent_router_node": intent_router_node, "memory_recall": memory_recall_node,
         **{node.__name__: node for node in (*BRANCHES, *TAIL)}}


def _tracked(name, node):
    async def run(state: VisitGraphState):
        return {**await node(state), "graph_nodes": [name]}
    return run


def _compile():
    graph = StateGraph(VisitGraphState)
    for name, node in NODES.items():
        graph.add_node(name, _tracked(name, node))
    graph.add_edge(START, "intent_router_node")
    graph.add_edge("intent_router_node", "memory_recall")
    graph.add_conditional_edges("memory_recall", route_edges, [node.__name__ for node in BRANCHES])
    for node in BRANCHES:
        graph.add_edge(node.__name__, "kg_context_node")
    graph.add_edge("kg_context_node", "hybrid_summary_node")
    graph.add_edge("hybrid_summary_node", "memory_episode_node")
    graph.add_edge("memory_episode_node", END)
    return graph.compile()


_GRAPH = _compile() if StateGraph is not None else None


async def _local_graph(state: VisitGraphState) -> VisitGraphState:
    """无 graph 可选依赖时使用相同的节点、条件边和并行汇合语义。"""
    state = state.copy()
    state.update(await intent_router_node(state))
    state.update(await memory_recall_node(state))
    branches = route_edges(state)
    updates = await asyncio.gather(*(NODES[name](state) for name in branches))
    for update in updates:
        state.update(update)
    state["graph_nodes"] = ["intent_router_node", "memory_recall", *branches]
    for node in TAIL:
        state.update(await node(state))
        state["graph_nodes"].append(node.__name__)
    return state


async def run_visit_graph(services: State, owner: str, body: OrchestrateInput) -> OrchestrateResponse:
    initial = VisitGraphState(services=services, owner=owner, body=body)
    if _GRAPH is None:
        result = await _local_graph(initial)
    else:
        # 请求状态含匿名会话与粘贴内容，禁止外部追踪和跨请求检查点。
        with tracing_context(enabled=False):
            result = await _GRAPH.ainvoke(initial)
    trace = [result[key] for key in ("intent_step", "policy_step", "weather_step", "map_step",
                                     "community_step", "company_step", "summary_step") if key in result]
    return OrchestrateResponse(
        episode_id=result["episode_id"], clarification=result["clarification"],
        intent=result["intent"], routing_trace=trace, weather_snapshot=result["weather"],
        hotel_policy_advice=result["advice"], local_highlights=result["highlights"],
        community_posts=result["posts"], combined_post_text=result["combined"], hybrid_summary=result["summary"],
        plan=result["plan"], kg_summary=result["kg"].summary, company_intel=result["company"],
        route_plan=result["route_plan"], web_intel=result.get("web_intel", []),
        role_prep_brief=result["role_prep_brief"], recalled_memories=result["recalled_memories"],
        graph_nodes=[name for name in NODES if name in result["graph_nodes"]],
    )
