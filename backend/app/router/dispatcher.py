"""MVP v5 统一路由执行器：按 ExecutionPolicy 精确按需执行，隔离三层证据，守住零幻觉底线。"""

import re
import secrets
from datetime import datetime
from time import perf_counter

from starlette.datastructures import State

from app.api.plan import local_context, render
from app.cities import coverage_notice
from app.engine.advice import hotel_advice, local_highlights
from app.engine.extract import extract_claims
from app.engine.intent import route_intent
from app.engine.role_prep import build_role_prep_brief
from app.engine.rules import SHANGHAI, rule
from app.engine.transit_graph import build_route_plan
from app.engine.verify import verify_claims
from app.mcp.company_intel import directory_intel
from app.memory.port import MemoryPort, SqliteMemoryAdapter
from app.providers.observations import WeatherObservation
from app.providers.weather import event_observation
from app.repositories import mvp_store
from app.router.classifier import classify_route
from app.router.partitioner import partition_utterance
from app.schemas.companion import EpisodeInput
from app.schemas.intent import Citation, OrchestrateInput, WeatherSnapshot
from app.schemas.policy import Catalog
from app.schemas.router import (
    DecisionDiff, DispatchRequest, DispatchResponse, EvidenceLayers,
    FieldPulseSummary, PolicyFactItem, PublicClueItem, RouteDecision,
    RuleEvidenceItem,
)
from app.schemas.visit import Eligibility, VisitContext


def _policy_facts_for_query(text: str, catalog: Catalog, city: str) -> list[PolicyFactItem]:
    """按需返回命中的官方硬规则（不伪造个人行程、不触发全量编排）。"""
    if city != "南京":
        return [PolicyFactItem(
            rule_id="COVERAGE",
            title=f"{city}政策覆盖说明",
            status="unsupported",
            summary=coverage_notice(city) + "请以当地官方渠道公告为准。",
        )]
    facts: list[PolicyFactItem] = []

    def src(codes: list[str]) -> list[Citation]:
        return [Citation(title=catalog.sources[c].title, url=str(catalog.sources[c].url))
                for c in codes if c in catalog.sources and catalog.sources[c].url]

    if re.search(r"补贴|补助|1000|报销|现金", text):
        cash = rule(catalog, "CASH")
        facts.append(PolicyFactItem(
            rule_id="CASH",
            title="原 1000 元一次性面试补贴已停发",
            status="expired",
            summary=f"南京原 {cash.data.yuan} 元面试补贴已于 {cash.until} 正式停止，不可计入当前预算；自订酒店未见市级普惠报销，需向招聘方或主办方确认。",
            evidence=list(cash.sources),
            sources=src(cash.sources),
        ))
    if re.search(r"驿站|宁青|免费住|住宿|连住|一类|二类|单次|全年|额度|资格", text):
        nq, a, b = rule(catalog, "NQ"), rule(catalog, "A").data, rule(catalog, "B").data
        facts.append(PolicyFactItem(
            rule_id="NQ",
            title="南京市宁青驿站过渡住宿规则",
            status="conditional",
            summary=(
                f"须符合来宁求职/入职、学历年龄毕业年限及在宁无住房等资格。"
                f"一类站单次≤{a.single}天/全年≤{a.annual}天（折算权重{a.weight}）；"
                f"二类站单次≤{b.single}天/全年≤{b.annual}天（折算权重{b.weight}）；"
                f"全年跨站共享≤{nq.data.max_units}折算单位且累计申请≤{nq.data.max_apps}次。"
                f"申请入口：{nq.data.entry}。"
            ),
            evidence=list(nq.sources),
            sources=src(nq.sources),
        ))
    if re.search(r"接驳|班车|专线|天隆寺|镜界", text):
        ai = rule(catalog, "AI")
        windows = "、".join(f"{s}–{e}" for s, e in ai.data.windows)
        facts.append(PolicyFactItem(
            rule_id="AI",
            title="软件谷 AI·镜界免费接驳专线规则",
            status="active",
            summary=(
                f"试运营路线：{ai.data.origin} → {ai.data.alight}（{ai.data.destination}），票价 {ai.data.fare_cny} 元。"
                f"仅限工作日高峰时段 {windows}，周末与法定节假日不覆盖，发车间隔以现场班次为准。"
            ),
            evidence=list(ai.sources),
            sources=src(ai.sources),
        ))
    if not facts:
        # 兜底返回宁青驿站与补贴两条核心摘要
        cash = rule(catalog, "CASH")
        nq = rule(catalog, "NQ")
        facts.append(PolicyFactItem(
            rule_id="NQ",
            title="南京市宁青驿站与补贴口径",
            status="conditional",
            summary=f"宁青驿站须核对求职及住房资格（一类≤5天、二类≤10天、年≤3次）；原 {cash.data.yuan} 元面试补贴已于 {cash.until} 停发。",
            evidence=[*nq.sources, *cash.sources],
            sources=src([*nq.sources, *cash.sources]),
        ))
    return facts


def _neutral_verify_context() -> VisitContext:
    """仅用于纯原帖核验时的中性南京基准上下文，不写入用户行程、不假设用户已符合资格；外地城市由 verify.py 拦截。"""
    now_day = datetime.now(SHANGHAI).date()
    return VisitContext(
        city="nanjing",
        purpose="interview",
        arrival_at=datetime(now_day.year, now_day.month, now_day.day, 7, 0, tzinfo=SHANGHAI),
        event_at=datetime(now_day.year, now_day.month, now_day.day, 10, 0, tzinfo=SHANGHAI),
        boarding_at=None,
        destination="yunmicheng",
        arrival_hub=None,
        needs_lodging=True,
        check_in=None,
        days=None,
        tier=None,
        eligibility=Eligibility(),
    )


def _infer_pulse_targets(route: RouteDecision, text: str) -> list[tuple[str, str, str]]:
    venue = route.scope.venue_id or "yunmicheng"
    spot = route.scope.spot_id or ("tianlongsi_exit3" if re.search(r"接驳|班车|天隆寺", text) else "east_gate")
    targets: list[tuple[str, str, str]] = []
    if re.search(r"东门|西门|南门|北门|入口|进不去|门禁|开放|能进", text):
        targets.append((venue, spot, "gate_access"))
    if re.search(r"预约|登记|访客码|报备", text):
        targets.append((venue, spot, "visitor_reg"))
    if re.search(r"接驳|班车|等车|等了|坐车", text):
        targets.append((venue, "tianlongsi_exit3", "shuttle_wait"))
    if re.search(r"排队", text):
        targets.append((venue, spot, "queue"))
    if re.search(r"食堂|吃饭|用餐", text):
        targets.append((venue, "canteen", "canteen"))
    if not targets:
        targets.append((venue, spot, "gate_access"))
    return list(dict.fromkeys(targets))


async def dispatch_request(
    services: State,
    owner: str,
    body: DispatchRequest,
    memory: MemoryPort | None = None,
) -> DispatchResponse:
    """MVP v5 主调度入口：按需执行，严格守护零幻觉与不变量。"""
    started = perf_counter()
    catalog = services.catalogs.get_active_catalog()
    # 严格走依赖注入：优先参数 memory，其次 app.state.memory（支持一键替换外部记忆组件），最后回退默认 SQLite
    mem = memory if memory is not None else getattr(services, "memory", None)
    if mem is None:
        mem = SqliteMemoryAdapter(services.db)
    executed_nodes = ["stage0_partitioner", "stage1_classifier"]

    partition = partition_utterance(body.user_message, body.quoted_post_text)
    route = classify_route(partition, body)
    no_persist = (
        "no_save" in partition.control_flags
        or "no_memory_learn" in partition.control_flags
        or partition.is_hypothetical
        or partition.for_other_person
    )

    # ===== 0. 模糊输入单步澄清（CLARIFY），不假装已生成行动卡 =====
    if route.control_action == "CLARIFY":
        executed_nodes.append("clarify_guard")
        return DispatchResponse(
            decision_id="ephemeral:" + secrets.token_hex(8),
            input_revision=1,
            result_revision=1,
            ruleset_version=catalog.version,
            partition=partition,
            route=route,
            headline="需要你补充一下本次具体诉求",
            direct_answer="你可以告诉我：想核验哪条帖子/政策，想查哪个园区的最新现场情况，或者打算哪天去哪座城市办什么事。",
            evidence=EvidenceLayers(),
            suggested_actions=["核验小红书/牛客帖子真假", "查南京补贴或宁青驿站政策", "查云密城东门近期实况", "规划来宁面试/考试攻略"],
            executed_nodes=executed_nodes,
            latency_ms=round(1000 * (perf_counter() - started), 3),
        )

    # ===== 0.5 UPDATE 合并先前持久化决策槽位（零 LLM 继承） =====
    if route.control_action == "UPDATE" and body.decision_id:
        prev = mvp_store.get_decision(services.db, decision_id=body.decision_id, owner_session=owner)
        if prev:
            prev_ctx = prev.get("context", {})
            prev_slots = dict(prev_ctx.get("personal_slots", {}))
            merged_slots = {**prev_slots, **{k: v for k, v in route.personal_slots.items() if v is not None}}
            # 若用户改成“不住酒店/当天往返”，必须清除旧 stay_nights，绝不残留原住宿天数！
            if route.personal_slots.get("needs_lodging") is False:
                merged_slots.pop("stay_nights", None)
                merged_slots["needs_lodging"] = False
            prev_scope = dict(prev_ctx.get("scope", {}))
            cur_scope = route.scope.model_dump()
            merged_scope = {
                **prev_scope,
                **{k: v for k, v in cur_scope.items() if v is not None and (k != "city" or cur_scope.get("city_explicit"))},
            }
            from app.router.classifier import NANJING_OTHER_DISTRICTS, _capabilities_for
            # 切换到外地城市，或明确切到南京非云密城片区（如“改到南京江宁开发区”）时，必须清空旧云密城场点！
            if (cur_scope.get("city_explicit") and cur_scope["city"] != "南京") or (
                cur_scope.get("venue_id") is None and NANJING_OTHER_DISTRICTS.search(partition.raw_masked)
            ):
                merged_scope["venue_id"] = None
                merged_scope["spot_id"] = None
                merged_slots.pop("venue_id", None)
                if cur_scope.get("city_explicit") and cur_scope["city"] != "南京":
                    merged_slots.pop("arrival_hub", None)
            new_scope = route.scope.model_validate(merged_scope)
            new_reasons = list(route.reasons)
            if new_scope.city == "南京" and new_scope.venue_id is None and "NANJING_NON_YUNMICHENG_DISTRICT" not in new_reasons:
                new_reasons.append("NANJING_NON_YUNMICHENG_DISTRICT")
            route = route.model_copy(update={
                "personal_slots": merged_slots,
                "scope": new_scope,
                "capabilities": _capabilities_for(new_scope),
                "reasons": new_reasons,
            })

    l1_rules: list[RuleEvidenceItem] = []
    l2_pulse: list[FieldPulseSummary] = []
    l3_clues: list[PublicClueItem] = []
    ad_warnings: list[str] = []
    policy_facts: list[PolicyFactItem] = []
    decision_diffs: list[DecisionDiff] = []
    suggested_actions: list[str] = []

    plan = None
    route_plan = None
    weather_snap = None
    hotel_adv = None
    highlights = None
    company_intel = None
    role_prep = None
    recalled_memories = []
    persisted_episode_id = None

    tools = set(route.execution.allowed_tools)

    # ===== 1. 覆盖边界拦截（外地未覆盖城市且非核验） =====
    if route.control_action == "UNSUPPORTED":
        executed_nodes.append("coverage_guard")
        city = route.scope.city
        headline = f"当前暂未覆盖「{city}」本地规则与现场服务"
        direct = (
            f"{coverage_notice(city)}我们不会用南京规则或云密城路线替代 {city} 行程。"
            "你可以粘贴具体网帖让我帮你识别通用风险与引流广告，或补充目标公司/岗位获取通用准备建议。"
        )
        policy_facts = _policy_facts_for_query(partition.raw_masked, catalog, city)
        suggested_actions = ["粘贴网帖做通用风险/引流鉴别", "按邀请函核对当地交通与政策", "切换到南京软件谷服务"]
        if no_persist:
            decision_id, inp_rev, res_rev = "ephemeral:" + secrets.token_hex(8), 1, 1
        else:
            decision_id = body.decision_id or secrets.token_hex(12)
            inp_rev, res_rev = mvp_store.save_decision(
                services.db,
                decision_id=decision_id,
                owner_session=owner,
                primary_route=route.primary_route,
                ruleset_version=catalog.version,
                city=city,
                venue_id=None,
                saved=False,
                context_payload={"scope": route.scope.model_dump(mode="json")},
                decision_payload={"primary_route": route.primary_route, "response_mode": route.response_mode},
            )
        return DispatchResponse(
            decision_id=decision_id,
            input_revision=inp_rev,
            result_revision=res_rev,
            ruleset_version=catalog.version,
            partition=partition,
            route=route,
            headline=headline,
            direct_answer=direct,
            evidence=EvidenceLayers(),
            policy_facts=policy_facts,
            suggested_actions=suggested_actions,
            executed_nodes=executed_nodes,
            latency_ms=round(1000 * (perf_counter() - started), 3),
        )

    # ===== 2. L1 经验断言核验（只核验 attributed_claim_text 或 verify 模式输入，绝不混入演示样本！） =====
    claim_source_text = partition.attributed_claim_text.strip()
    if not claim_source_text and body.mode_hint == "verify":
        claim_source_text = partition.raw_masked
    if "claim_extract" in tools and claim_source_text:
        executed_nodes.append("l1_claim_verify")
        extracted = await extract_claims(claim_source_text, False, services.llm)
        verify_ctx = body.override_context or _neutral_verify_context()
        verdicts = verify_claims(extracted.claims, verify_ctx, catalog)
        for claim, verdict in zip(extracted.claims, verdicts, strict=True):
            l1_rules.append(RuleEvidenceItem(
                claim_id=verdict.claim_id,
                quote=claim.quote,
                kind=claim.kind,
                fact=verdict.fact,
                fit=verdict.fit,
                ad=verdict.ad,
                light=verdict.light,
                reasons=verdict.reasons,
                action=verdict.action,
                evidence=verdict.evidence,
            ))
            if verdict.ad != "none":
                ad_warnings.append(f"检测到站外引流风险（{claim.quote[:32]}）：请走官方渠道，勿私下转账或留联系方式。")

    # ===== 3. L1 官方政策查询 =====
    if "policy_lookup" in tools:
        executed_nodes.append("l1_policy_lookup")
        policy_facts = _policy_facts_for_query(partition.raw_masked, catalog, route.scope.city)

    # ===== 4. L2 场点实况脉搏（Venue Pulse，仅查已落库且未过期/未撤销观察） =====
    if "venue_pulse" in tools and route.capabilities.social_pulse == "available":
        executed_nodes.append("l2_venue_pulse")
        for v_id, s_id, o_type in _infer_pulse_targets(route, partition.raw_masked):
            l2_pulse.append(mvp_store.aggregate_pulse(services.db, venue_id=v_id, spot_id=s_id, obs_type=o_type))

    # ===== 5. 企业与公开面经检索（仅在授权时触发） =====
    if "company_role_prep" in tools or "company_intel" in tools:
        executed_nodes.append("company_intel")
        company_intel = await services.company_intel.fetch(route.scope.target_company)
        web_items = []
        if "public_search" in tools:
            executed_nodes.append("l3_public_search")
            # 仅用脱敏的结构化意图查询公开来源
            from app.schemas.intent import Intent
            search_intent = Intent(
                context=_neutral_verify_context(),
                requested_city=route.scope.city,
                city_supported=route.scope.city == "南京",
                purpose=route.scope.purpose or "interview",
                arrival_hub=None,
                target_company=route.scope.target_company,
                target_role=route.scope.target_role,
                needs_lodging=False,
                hotel_self_booked=False,
                asks_food=False,
                asks_community=True,
                asks_policy=False,
                source="local",
                assumptions=[],
            )
            web_items = await services.tinyfish.search(search_intent)
            l3_clues = [
                PublicClueItem(
                    title=w.title, url=w.url, site_name=w.site_name, snippet=w.snippet,
                    category=w.category, verified_official=False,
                )
                for w in web_items
            ]
        role_prep = build_role_prep_brief(
            type("IntentProxy", (), {
                "purpose": route.scope.purpose or "interview",
                "target_company": route.scope.target_company,
                "target_role": route.scope.target_role,
            })(),
            company_intel,
            web_items,
        )

    # ===== 6. GUIDE 攻略分支（严格仅对南京云密城构建云密城计划；外地城市与南京其他片区绝不套用云密城！） =====
    if "guide_cards" in tools or "guide_recalc" in tools:
        executed_nodes.append("guide_plan")
        is_yunmicheng = route.scope.city == "南京" and route.scope.venue_id == "yunmicheng"
        if route.scope.city != "南京":
            # 外地城市（含“去赣州面试+听说宁青驿站”“改到苏州面试”）：绝不生成南京云密城 plan 或路线！
            if not policy_facts:
                policy_facts = _policy_facts_for_query(partition.raw_masked, catalog, route.scope.city)
        elif not is_yunmicheng:
            # 南京非云密城片区（如江宁开发区）：绝不强套云密城行动卡或导出云密城接驳！
            if not policy_facts:
                policy_facts = _policy_facts_for_query(partition.raw_masked, catalog, "南京")
        else:
            # 构造纯净本人行程输入（UPDATE 合并后的槽位同步拼入，强制零 LLM 重算）
            clean_parts = []
            if route.control_action == "UPDATE":
                s = route.personal_slots
                if s.get("event_date_hint"):
                    clean_parts.append(str(s["event_date_hint"]))
                if s.get("arrival_hub"):
                    clean_parts.append(f"从{s['arrival_hub']}出发")
                if route.scope.venue_id == "yunmicheng":
                    clean_parts.append("去南京软件谷云密城")
                if s.get("purpose"):
                    clean_parts.append({"interview": "面试", "exam": "考试", "hackathon": "参赛", "conference": "参会"}.get(str(s["purpose"]), "面试"))
                if s.get("needs_lodging") is False:
                    clean_parts.append("不住酒店，当天往返")
                elif s.get("stay_nights"):
                    clean_parts.append(f"住{s['stay_nights']}晚")
            clean_guide_msg = "，".join(clean_parts) if clean_parts else (
                partition.user_fact_text or partition.hypothetical_text or partition.user_goal_text or body.user_message
            )
            for ref in partition.coreferences:
                if ref.field == "event_date" and ref.resolved_value not in clean_guide_msg:
                    clean_guide_msg = f"{ref.resolved_value}，{clean_guide_msg}"

            guide_input = OrchestrateInput(
                user_message=clean_guide_msg,
                override_context=body.override_context,
                use_live_llm=False if route.control_action == "UPDATE" else body.use_live_llm,
                auto_fetch_community=False,
            )
            parsed = await route_intent(
                guide_input, services.llm, services.demo.context, datetime.now(SHANGHAI).date()
            )
            ctx = local_context(parsed.context)

            if "weather" in tools and is_yunmicheng:
                executed_nodes.append("weather_node")
                try:
                    weather_snap = await services.weather.snapshot(ctx.event_at)
                except Exception:
                    weather_snap = WeatherSnapshot()
            if route.scope.city == "南京":
                hotel_adv = hotel_advice(ctx, catalog)
                if is_yunmicheng:
                    highlights = local_highlights(ctx, catalog)

            extracted_claims = (await extract_claims(claim_source_text, False, services.llm)).claims if claim_source_text else []
            session = services.plans.create(owner, catalog, ctx, extracted_claims, "partial" if extracted_claims else "none", "not_requested")
            weather_obs = event_observation(weather_snap) if weather_snap else WeatherObservation(status="not_requested")
            plan = render(session, routes={}, route_status="not_requested", weather=weather_obs, reused=route.control_action == "UPDATE")

            if "route_plan" in tools and is_yunmicheng:
                shuttle_active = plan.cards.interview_day.travel[0].code == "SHUTTLE_CANDIDATE"
                route_plan = build_route_plan(ctx.arrival_hub, shuttle_active, catalog)

            # 记忆只读召回（MemoryPort 解耦：禁存模式零外发，正常模式仅用结构化场景字段检索，绝不外发原始自由文本）
            pref_query = "" if no_persist else " ".join(
                filter(None, (route.scope.city, route.scope.venue_id, route.scope.purpose, route.scope.target_company, route.scope.target_role))
            )
            prefs = mem.recall_preferences(owner, query=pref_query)
            pref_labels = {p.content for p in prefs}
            if "预算敏感" in pref_labels and ctx.needs_lodging and route.scope.city == "南京":
                decision_diffs.append(DecisionDiff(
                    area="lodging",
                    before="默认优先展示周边经济酒店参考",
                    after="优先提示核验宁青驿站免费住宿资格，同时保留可退酒店作为基准预算备选",
                    because="检测到你此前标记过「预算敏感」偏好",
                    evidence=["preference:预算敏感"],
                    changes=["recommendation_order"],
                    unchanged=["baseline_budget", "policy_eligibility", "booking_status"],
                ))
            for pulse in l2_pulse:
                if pulse.status in ("disputed", "corroborated", "confirmed") and pulse.leading_value in ("closed", "missed_or_no_bus", "reservation_required"):
                    decision_diffs.append(DecisionDiff(
                        area="venue_access",
                        before="按常规入口/接驳安排到访",
                        after=f"优先预留备选入口或常规交通（{pulse.summary_text}）",
                        because="近期访客结构化实测提示存在现场变动或分歧",
                        evidence=[f"pulse:{pulse.venue_id}:{pulse.spot_id}:{pulse.obs_type}:{pulse.status}"],
                        changes=["plan_b_promoted", "risk_highlight"],
                        unchanged=["policy_eligibility", "baseline_budget"],
                    ))

            # 仅在 ExecutionPolicy 明确授权时才落库 Episode 或学习偏好
            if route.execution.allow_memory_learn:
                mem.learn_preferences(owner, partition.user_fact_text)
            recalled_memories = mem.recall_episodes(
                owner,
                event_date=ctx.event_at.date(),
                purpose=ctx.purpose,
                target_company=route.scope.target_company,
                target_role=route.scope.target_role,
                city=route.scope.city,
            )
            if route.execution.allow_episode_write:
                receipt = mem.record_episode(
                    owner,
                    EpisodeInput(
                        event_date=ctx.event_at.date(),
                        city=route.scope.city,
                        purpose=ctx.purpose,
                        target_company=route.scope.target_company,
                        target_role=route.scope.target_role,
                        arrival_hub=ctx.arrival_hub,
                        estimated_budget=0,
                        reusable_lesson="按确认条件生成行动方案，出发前复核官方公告与现场入口。",
                    ),
                )
                persisted_episode_id = receipt.episode_id if receipt is not None else None

    # ===== 7. 生成清晰的结论摘要与可执行下一步动作 =====
    headline, direct_answer, suggested_actions = _compose_response_copy(
        route, partition, l1_rules, l2_pulse, policy_facts, company_intel, route_plan
    )

    if no_persist:
        # 严格尊重 no_save / 假设 / 代人查询：绝不写入 decision_session，零落盘！
        decision_id, inp_rev, res_rev = "ephemeral:" + secrets.token_hex(8), 1, 1
    else:
        decision_id = body.decision_id or secrets.token_hex(12)
        context_payload = {
            "scope": route.scope.model_dump(mode="json"),
            "personal_slots": route.personal_slots,
            "coreferences": [c.model_dump(mode="json") for c in partition.coreferences],
        }
        # 决策摘要仅存脱敏元信息与状态码，绝不把原帖摘录写入 SQLite！
        decision_payload = {
            "primary_route": route.primary_route,
            "response_mode": route.response_mode,
            "l1_lights": [r.light for r in l1_rules],
            "l2_statuses": [p.status for p in l2_pulse],
            "policy_rule_ids": [f.rule_id for f in policy_facts],
        }
        inp_rev, res_rev = mvp_store.save_decision(
            services.db,
            decision_id=decision_id,
            owner_session=owner,
            primary_route=route.primary_route,
            ruleset_version=catalog.version,
            city=route.scope.city,
            venue_id=route.scope.venue_id,
            saved=bool(body.save_episode and route.execution.allow_episode_write),
            context_payload=context_payload,
            decision_payload=decision_payload,
        )

    return DispatchResponse(
        decision_id=decision_id,
        input_revision=inp_rev,
        result_revision=res_rev,
        ruleset_version=catalog.version,
        partition=partition,
        route=route,
        headline=headline,
        direct_answer=direct_answer,
        evidence=EvidenceLayers(
            l1_rules=l1_rules,
            l2_field_pulse=l2_pulse,
            l3_public_clues=l3_clues,
            ad_warnings=ad_warnings,
        ),
        policy_facts=policy_facts,
        decision_diffs=decision_diffs,
        suggested_actions=suggested_actions,
        plan=plan,
        route_plan=route_plan,
        weather_snapshot=weather_snap,
        hotel_policy_advice=hotel_adv,
        local_highlights=highlights,
        company_intel=company_intel,
        role_prep_brief=role_prep,
        recalled_memories=recalled_memories,
        executed_nodes=executed_nodes,
        latency_ms=round(1000 * (perf_counter() - started), 3),
        persisted_episode_id=persisted_episode_id,
    )


def _compose_response_copy(
    route: RouteDecision,
    partition,
    l1_rules: list[RuleEvidenceItem],
    l2_pulse: list[FieldPulseSummary],
    policy_facts: list[PolicyFactItem],
    company_intel,
    route_plan,
) -> tuple[str, str, list[str]]:
    actions: list[str] = []
    if route.primary_route == "POLICY" and not l1_rules and route_plan is None:
        if policy_facts:
            f0 = policy_facts[0]
            return (
                f"政策核查：{f0.title}",
                " ".join(f.summary for f in policy_facts),
                ["核对个人资格初筛", "按此政策规划本次行程"],
            )
    if route.primary_route == "EXPERIENCE":
        if l1_rules:
            reds = [r for r in l1_rules if r.light == "red"]
            yellows = [r for r in l1_rules if r.light == "yellow"]
            greens = [r for r in l1_rules if r.light == "green"]
            if reds:
                headline = f"经验核验发现 {len(reds)} 处高风险/冲突点（红灯）"
                direct = "；".join(f"「{r.quote}」→ {r.action}" for r in reds[:3])
            elif yellows:
                headline = f"经验核验完成：{len(yellows)} 项需进一步核实（黄灯）"
                direct = "；".join(f"「{r.quote}」→ {r.action}" for r in yellows[:3])
            else:
                headline = f"经验核验完成：{len(greens)} 项与官方口径一致"
                direct = "；".join(f"「{r.quote}」→ {r.action}" for r in greens[:3])
            if partition.coreferences:
                direct += "（已按你引用的日期做临时推算，实际出发前请确认具体日期。）"
            actions = ["查看官方依据原文", "按核验结果生成我的行动攻略"]
            if route.capabilities.social_pulse == "available":
                actions.append("生成群聊求证卡核实最新现场")
            return headline, direct, actions
        if company_intel:
            return (
                f"{company_intel.company_name} 公开经验与准备要点",
                f"行业方向：{company_intel.industry}。{company_intel.gate_tips} 准备建议：{'；'.join(company_intel.interview_focus[:2])}。",
                ["查看岗位准备清单", "安排本次到访攻略"],
            )
    if route.primary_route == "SOCIAL":
        if "social_correction_draft" in route.execution.allowed_tools:
            return (
                "收到你的现场变动反馈（尚未自动改写公共规则）",
                "已为你先保留备选通行建议；你可以一键确认提交结构化现场实测，经独立多源印证或核验后将帮助下一位到访者。",
                ["1秒提交结构化现场实测", "生成群聊求证卡同步给同场伙伴", "切换备选入口/常规交通"],
            )
        if l2_pulse:
            p0 = l2_pulse[0]
            headline = f"现场实况脉搏：{p0.status.upper()}（近期 {p0.total_valid} 条有效反馈）"
            return headline, p0.summary_text, ["生成群聊求证卡问问刚去过的人", "我刚到过这里，1秒打卡", "查看备选入口方案"]
    # GUIDE 或复合决策
    parts: list[str] = []
    if l1_rules:
        reds = [r for r in l1_rules if r.light == "red"]
        if reds:
            parts.append(f"原帖发现 {len(reds)} 处冲突/过期：{reds[0].action}")
    if "NANJING_NON_YUNMICHENG_DISTRICT" in route.reasons:
        parts.append("你前往的是南京非云密城片区，本次只提供南京市级政策与通用准备，不套用云密城专属接驳路线。")
    elif route_plan is not None:
        parts.append(f"路线参考：{route_plan.origin_hub} → {route_plan.destination}，预计 {route_plan.estimated_minutes} 分钟（{route_plan.shuttle_status_label}）。")
    if policy_facts:
        parts.append(policy_facts[0].summary)
    if l2_pulse and l2_pulse[0].total_valid > 0:
        parts.append(l2_pulse[0].summary_text)
    if not route.execution.allow_episode_write and not route.execution.allow_memory_learn and (
        partition.is_hypothetical or partition.for_other_person or "no_save" in partition.control_flags
    ):
        parts.append("本次按你的要求仅作只读模拟，未写入个人行程、决策或偏好记忆。")
    headline = f"{route.scope.city}行动决策方案" if route.scope.venue_id != "yunmicheng" else "南京软件谷 · 云密城行动决策方案"
    if route.scope.city != "南京":
        direct = " ".join(parts) or f"{coverage_notice(route.scope.city)}请按邀请函核对当地地址、交通与政策。"
    else:
        direct = " ".join(parts) or "已按当前条件生成可执行行动卡，出发前请对照邀请函核对具体时间与入口。"
    actions = ["改个时间零 LLM 重算", "查看官方依据", "我刚到过这里，1秒打卡"]
    if route.capabilities.social_pulse == "available":
        actions.append("生成群聊求证卡")
    return headline, direct, actions
