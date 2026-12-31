"""四类一级任务分类器、地域/场点能力覆盖矩阵与确定性执行守卫。"""

import re

from app.cities import CITIES, CITY
from app.engine.companies import DIRECTORY, detect_company, detect_role
from app.schemas.router import (
    CapabilityMatrix, ControlAction, DispatchRequest, ExecutionPolicy,
    PartitionResult, PrimaryRoute, RouteDecision, RouteTask, ScopeSpec,
)

# 南京市内非软件谷云密城区域，防止“去南京江宁开发区开会”错误落到云密城接驳与地图
NANJING_OTHER_DISTRICTS = re.compile(
    r"江宁(?:开发区|区)?|江北(?:新区|研创园)?|仙林|河西|新街口|鼓楼(?:区)?|玄武(?:区)?|建邺(?:区)?|栖霞(?:区)?|浦口(?:区)?|秦淮(?:区)?|六合|溧水|高淳"
)
YUNMICHENG_SIGNALS = re.compile(r"云密城|软件谷|天隆寺|宁双路|软件大道|镜界专线|软件谷接驳")
UNKNOWN_DEST_CITY_RE = re.compile(
    r"(?:去|到|赴|在)\s*([\u4e00-\u9fff]{2,3})(?:市)?\s*(?:面试|考试|笔试|参赛|参会|开会|黑客松|出差)"
)
NOT_CITY_WORDS = frozenset({
    "软件谷", "云密城", "天隆寺", "新街口", "明天", "后天", "今天", "下周", "周末", "这里", "那里",
    "园区", "公司", "单位", "现场", "东门", "西门", "南门", "北门", "考场", "酒店", "驿站", "本地", "外地",
    "华为", "中兴", "润和", "满帮", "诚迈", "浩鲸", "亚信", "阿里", "腾讯", "字节", "百度", "美团", "小米", "网易",
})

POLICY_SIGNAL_RE = re.compile(
    r"政策|补贴|补助|报销|宁青|驿站|免费住|资格|申请(?:条件|次数|上限)|单次|全年|额度|停发|还有吗|能领吗|1000元"
    r"|(?:节假日|国庆|五一|春节|调休|周末).{0,12}(?:接驳|班车|专线)"
)
SOCIAL_QUERY_RE = re.compile(
    r"(?:今天|最近|现在|刚才|刚刚|目前).{0,12}(?:去过|人多|排队|预约|能进|关了|开没开|开放|放行|好进|有车|等了|访客.{0,6}(?:能|可以))"
    r"|有(?:没有)?(?:去过|在现场|刚去)的人|东门|西门|南门|北门|访客登记现在|门禁现在|进不去|求证|实况|刚到.{0,8}(?:门|入口|站)"
)
SOCIAL_REPORT_RE = re.compile(
    r"(?:我)?(?:刚到|刚刚到|刚去过|刚出来|亲测|实测|刚坐上|没等到车).{0,24}(?:进不去|要预约|需要预约|可以直接进|关了|排队|等了|没车|准时|可用|不可用)"
)
GUIDE_ACTION_RE = re.compile(
    r"怎么走|怎么去|怎么到|路线|安排|攻略|规划|行程|坐什么车|地铁|多少钱|花销|预算(?:多少|单|估算|清单)|穿什么|带什么|天气|住哪|吃什么|周边吃|备选"
)
UPDATE_RE = re.compile(
    r"^(?:把)?(?:时间|日期|上车时间|出发地|住宿|天数)?(?:改成|改到|换到|调到|改为|换成|改期)"
)
EXPERIENCE_SEARCH_RE = re.compile(
    r"面经|面试(?:通常|一般|常)?问什么|考什么|面试流程|怎么准备|风评|口碑|避坑|经验帖|攻略靠谱吗|小红书|牛[客哥]"
)
SPOT_PATTERNS = (
    ("east_gate", r"东门"),
    ("west_gate", r"西门"),
    ("south_gate", r"南门"),
    ("north_gate", r"北门"),
    ("tianlongsi_exit3", r"天隆寺|3号口|接驳|班车"),
    ("canteen", r"食堂|吃饭|餐厅"),
)


def _detect_purpose(text: str) -> str | None:
    for name, pattern in (
        ("hackathon", r"参赛|黑客松|比赛|竞赛|hackathon"),
        ("conference", r"参会|开会|会议|论坛|峰会|大会|交流会"),
        ("interview", r"面试|求职|应聘|面谈|面经|找工作"),
        ("exam", r"考试|笔试|考场|准考证"),
    ):
        if re.search(pattern, text, re.I):
            return name
    return None


def _resolve_scope(partition: PartitionResult, body: DispatchRequest) -> ScopeSpec:
    # 城市与企业只从 user_fact + user_goal + hypothetical（模拟用）解析，绝不把 attributed_claim 中的外地城市污染为本人目的地！
    own_text = "，".join(p for p in (partition.user_fact_text, partition.user_goal_text, partition.hypothetical_text) if p)
    claim_text = partition.attributed_claim_text

    city = "南京"
    city_explicit = False
    city_known = True

    # 1. 优先识别本人语句中的已知城市
    directed_city = None
    fallback_city = None
    for match in CITY.finditer(own_text):
        before, after = own_text[:match.start()].rstrip(), own_text[match.end():].lstrip()
        if before.endswith(("从", "来自", "不去", "不是", "离开")) or after.startswith(("出发", "飞往", "坐车去", "时间", "时区")):
            continue
        if before.endswith(("去", "到", "往", "赴", "在", "来", "抵达", "改为", "城市是", "目的地是")):
            directed_city = match[1]
        elif not re.match(r"(?:研发中心|研究所|分公司|分部|时间)", after):
            fallback_city = match[1]

    if directed_city or fallback_city:
        city = directed_city or fallback_city
        city_explicit = True
        city_known = city in CITIES
    elif m := UNKNOWN_DEST_CITY_RE.search(own_text):
        cand = m[1]
        if cand not in NOT_CITY_WORDS and cand.casefold() not in DIRECTORY:
            city = cand
            city_explicit = True
            city_known = False
    elif claim_text and (not own_text.strip() or (body.quoted_post_text and not directed_city and not fallback_city)):
        # 独立原帖核验（用户未说自己去哪）：按原帖本身提及的城市确定作用域，绝不把苏州帖子误判成南京
        if cm := CITY.search(claim_text):
            city = cm[1]
            city_explicit = True
            city_known = city in CITIES

    # 2. 解析场点（严格区分云密城 vs 南京其他片区！）
    venue_id: str | None = None
    spot_id: str | None = None
    check_text = own_text or claim_text
    if city == "南京":
        if YUNMICHENG_SIGNALS.search(check_text):
            venue_id = "yunmicheng"
        elif NANJING_OTHER_DISTRICTS.search(check_text):
            venue_id = None
        elif re.search(r"东门|西门|南门|北门|园区|食堂", check_text) and not NANJING_OTHER_DISTRICTS.search(check_text):
            venue_id = "yunmicheng"
    for sid, pat in SPOT_PATTERNS:
        if re.search(pat, check_text):
            spot_id = sid
            break

    # 3. 公司与岗位（排除未收录城市名被误识别成公司）
    company = detect_company(own_text) if own_text else None
    if company and (company == city or (not city_known and company in own_text and company == city)):
        company = None
    if not company and not own_text and claim_text:
        company = detect_company(claim_text)
    role = detect_role(own_text.replace(company, "") if company else own_text)
    purpose = _detect_purpose(own_text) or (_detect_purpose(claim_text) if not own_text else None)

    return ScopeSpec(
        city=city,
        city_explicit=city_explicit,
        city_known=city_known,
        venue_id=venue_id,
        spot_id=spot_id,
        purpose=purpose,
        target_company=company,
        target_role=role,
    )


def _capabilities_for(scope: ScopeSpec) -> CapabilityMatrix:
    if scope.city == "南京":
        if scope.venue_id == "yunmicheng":
            return CapabilityMatrix(
                policy="available",
                transit="available",
                venue_ops="available",
                social_pulse="available",
                public_experience="available",
            )
        return CapabilityMatrix(
            policy="available",
            transit="partial",
            venue_ops="unsupported",
            social_pulse="unsupported",
            public_experience="available",
        )
    return CapabilityMatrix(
        policy="unsupported",
        transit="unsupported",
        venue_ops="unsupported",
        social_pulse="unsupported",
        public_experience="available" if scope.city_known else "partial",
    )


def _extract_personal_slots(partition: PartitionResult, scope: ScopeSpec) -> dict[str, str | int | bool | None]:
    """只从 user_fact_text + coreferences 提取本人条件，绝不从 attributed_claim 复制！"""
    slots: dict[str, str | int | bool | None] = {}
    text = partition.user_fact_text
    # 仅本人事实语句显式说出城市时才写入 personal_slots，绝不把独立原帖里的外地城市写进本人槽位！
    if text and scope.city_explicit and (scope.city in text):
        slots["city"] = scope.city
    if scope.venue_id:
        slots["venue_id"] = scope.venue_id
    if scope.purpose:
        slots["purpose"] = scope.purpose
    if scope.target_company:
        slots["target_company"] = scope.target_company
    if scope.target_role:
        slots["target_role"] = scope.target_role
    if text:
        if m := re.search(r"((?:下个?|本|这)?(?:周|星期|礼拜)[一二三四五六日天]|今天|明天|后天|\d{1,2}月\d{1,2}[日号]?)", text):
            slots["event_date_hint"] = m[1]
        if m := re.search(r"南京南站?|南京站|(?:南京)?禄口(?:国际)?机场|天隆寺|新街口|市内出发", text):
            slots["arrival_hub"] = "南京南站" if m[0] == "南京南" else m[0]
        if m := re.search(r"(?:只?住|连?住|订|待|停留)\s*(\d+|[一二两三四五六七八九十]+)\s*[晚夜天]", text):
            cn = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
            slots["stay_nights"] = int(m[1]) if m[1].isdigit() else cn.get(m[1], 1)
            slots["needs_lodging"] = True
        elif re.search(r"不住|不过夜|当天往返|不需要住|不用住", text):
            slots["needs_lodging"] = False
    for ref in partition.coreferences:
        if ref.field == "event_date" and "event_date_hint" not in slots:
            slots["event_date_hint"] = ref.resolved_value
            slots["event_date_inferred_from_claim"] = True
    return slots


def classify_route(partition: PartitionResult, body: DispatchRequest) -> RouteDecision:
    """确定性任务分类与权限守卫，输出结构化 RouteDecision。"""
    scope = _resolve_scope(partition, body)
    caps = _capabilities_for(scope)
    slots = _extract_personal_slots(partition, scope)

    own_text = "，".join(p for p in (partition.user_fact_text, partition.user_goal_text, partition.hypothetical_text) if p)
    full_text = partition.raw_masked
    has_claims = bool(partition.attributed_claim_text.strip())
    has_user_trip = bool(
        slots.get("event_date_hint")
        or slots.get("arrival_hub")
        or slots.get("stay_nights") is not None
        or body.override_context is not None
    )

    # 控制动作检测：局部修改/重算
    if body.decision_id and UPDATE_RE.search(own_text or full_text):
        upd_reasons = ["EXPLICIT_UPDATE_NO_RESCAN"]
        if scope.city == "南京" and scope.venue_id is None and NANJING_OTHER_DISTRICTS.search(own_text or full_text):
            upd_reasons.append("NANJING_NON_YUNMICHENG_DISTRICT")
        return RouteDecision(
            primary_route="GUIDE",
            control_action="UPDATE",
            tasks=[RouteTask(id="t1", intent="recalculate_guide", route="GUIDE")],
            scope=scope,
            capabilities=caps,
            personal_slots=slots,
            confidence_intent=0.95,
            confidence_entity=0.92,
            execution=ExecutionPolicy(
                allowed_tools=["guide_recalc"],
                fast_path=True,
                external_search=False,
                allow_episode_write=False,
                allow_memory_learn=False,
                allow_demo_fallback=False,
            ),
            response_mode="guide_plan",
            reasons=upd_reasons,
        )

    # 识别各个维度的真实需求信号
    wants_social_report = bool(SOCIAL_REPORT_RE.search(full_text))
    wants_social = (
        body.mode_hint == "social"
        or wants_social_report
        or bool(SOCIAL_QUERY_RE.search(own_text or full_text))
    )
    wants_policy = (
        body.mode_hint == "policy"
        or bool(POLICY_SIGNAL_RE.search(full_text))
        or bool(re.search(r"(?:接驳|班车|专线).{0,8}(?:时间|时段|周末|周[六日天]|每天|工作日|免费|有车|开吗|运营|发车)", full_text))
    )
    wants_experience_verify = body.mode_hint == "verify" or has_claims
    wants_experience_search = bool(EXPERIENCE_SEARCH_RE.search(own_text)) and not has_claims
    wants_guide = (
        body.mode_hint == "guide"
        or body.override_context is not None
        or bool(GUIDE_ACTION_RE.search(own_text))
        or (
            has_user_trip
            and not wants_social
            and not (wants_policy and not re.search(r"安排|规划|路线|攻略|怎么走|怎么去|住哪|多少钱|穿什么|预算", own_text))
            and not (wants_experience_verify and not re.search(r"怎么办|安排|规划|路线|攻略|怎么走|怎么去|能用吗|预算", own_text))
        )
    )

    # 特别处理：像“听说周六没接驳，那我周六去怎么办？” / “帖子说周末有接驳，帮我安排路线” -> 核验 + 政策 + 攻略复合路由
    if wants_experience_verify and re.search(r"怎么办|帮我安排|安排路线|怎么走|怎么去|能用吗", partition.user_goal_text or own_text):
        if re.search(r"怎么办|帮我安排|安排路线|怎么走|怎么去", partition.user_goal_text or own_text) and (
            has_user_trip or re.search(r"路线|怎么走|怎么去", own_text)
        ):
            wants_guide = True
        if re.search(r"能用吗|补贴|驿站|接驳", full_text):
            wants_policy = True

    # 特别处理：如“我刚到，东门进不去了” -> SOCIAL（纠错） + GUIDE（备选路线/入口）
    if wants_social_report:
        wants_guide = True

    # 特别处理：纯查询一个未覆盖城市的行程（如“去赣州面试”），但显式 verify 模式必须继续走 L1 原帖核验！
    if scope.city != "南京" and not has_claims and not wants_experience_search and body.mode_hint != "verify":
        control: ControlAction = "UNSUPPORTED" if (wants_policy or wants_social or not scope.city_known) else "NONE"
        tasks: list[RouteTask] = []
        primary: PrimaryRoute = "POLICY" if wants_policy else "SOCIAL" if wants_social else "GUIDE"
        if wants_policy:
            tasks.append(RouteTask(id="t1", intent="check_policy_coverage", route="POLICY"))
        elif wants_social:
            tasks.append(RouteTask(id="t1", intent="check_social_coverage", route="SOCIAL"))
        else:
            tasks.append(RouteTask(id="t1", intent="general_prep_out_of_coverage", route="GUIDE"))
        return RouteDecision(
            primary_route=primary,
            control_action=control,
            tasks=tasks,
            scope=scope,
            capabilities=caps,
            personal_slots=slots,
            confidence_intent=0.90,
            confidence_entity=0.88 if scope.city_known else 0.72,
            execution=ExecutionPolicy(
                allowed_tools=["coverage_check"] + (["public_search"] if body.allow_external_search else []),
                fast_path=True,
                external_search=body.allow_external_search and "no_external_search" not in partition.control_flags,
                allow_episode_write=False,
                allow_memory_learn=False,
                allow_demo_fallback=False,
            ),
            response_mode="unsupported" if control == "UNSUPPORTED" else "guide_plan",
            reasons=["OUT_OF_COVERAGE_CITY"],
        )

    # 组装有依赖的任务 DAG
    tasks = []
    tid = 0

    def add_task(intent: str, route: PrimaryRoute, deps: list[str] | None = None) -> str:
        nonlocal tid
        tid += 1
        task_id = f"t{tid}"
        tasks.append(RouteTask(id=task_id, intent=intent, route=route, depends_on=deps or []))
        return task_id

    exp_id = None
    pol_id = None
    soc_id = None

    if wants_experience_verify:
        exp_id = add_task("verify_claim", "EXPERIENCE")
        if wants_policy or re.search(r"驿站|补贴|接驳|班车|免费住|1000元", partition.attributed_claim_text):
            pol_id = add_task("check_policy", "POLICY", [exp_id])
    elif wants_experience_search:
        exp_id = add_task("retrieve_experience", "EXPERIENCE")

    if wants_policy and pol_id is None:
        pol_id = add_task("lookup_policy", "POLICY", [exp_id] if exp_id else [])

    if wants_social:
        soc_intent = "report_field_correction" if wants_social_report else "query_venue_pulse"
        soc_id = add_task(soc_intent, "SOCIAL")

    if wants_guide:
        deps = [d for d in (exp_id, pol_id, soc_id) if d is not None]
        add_task("build_action_guide", "GUIDE", deps)

    if not tasks:
        # 模糊/寒暄输入（如“你好”）走单步澄清 CLARIFY，不谎称已生成行动卡
        return RouteDecision(
            primary_route="GUIDE",
            control_action="CLARIFY",
            tasks=[],
            scope=scope,
            capabilities=caps,
            personal_slots=slots,
            missing_required_slots=["intent"],
            confidence_intent=0.35,
            confidence_entity=0.50,
            execution=ExecutionPolicy(
                allowed_tools=[],
                fast_path=True,
                external_search=False,
                allow_episode_write=False,
                allow_memory_learn=False,
                allow_demo_fallback=False,
            ),
            response_mode="clarify",
            reasons=["AMBIGUOUS_INPUT_CLARIFY"],
        )

    # 决定 primary_route 与 response_mode
    if wants_experience_verify:
        primary_route: PrimaryRoute = "EXPERIENCE"
    elif wants_social and not wants_guide:
        primary_route = "SOCIAL"
    elif wants_social_report:
        primary_route = "SOCIAL"
    elif wants_policy and not wants_guide and not wants_experience_search:
        primary_route = "POLICY"
    elif wants_experience_search and not wants_guide:
        primary_route = "EXPERIENCE"
    else:
        primary_route = "GUIDE"

    distinct_routes = {t.route for t in tasks}
    if len(distinct_routes) > 1 and "GUIDE" in distinct_routes:
        response_mode = "hybrid_decision"
    elif primary_route == "EXPERIENCE":
        response_mode = "claim_verdict"
    elif primary_route == "POLICY":
        response_mode = "policy_answer"
    elif primary_route == "SOCIAL":
        response_mode = "social_pulse"
    else:
        response_mode = "guide_plan"

    # 组装严格的工具白名单（严禁政策问答跑天气/地图/社区样本/写行程！）
    allowed_tools: list[str] = []
    if exp_id:
        allowed_tools.append("claim_extract" if wants_experience_verify else "company_role_prep")
    if pol_id:
        allowed_tools.append("policy_lookup")
    if soc_id:
        allowed_tools.append("venue_pulse")
        if wants_social_report:
            allowed_tools.append("social_correction_draft")
    if wants_guide:
        allowed_tools.append("guide_cards")
        if caps.transit == "available":
            allowed_tools.append("route_plan")
        if scope.purpose == "interview" or scope.target_company:
            allowed_tools.append("company_intel")
        if re.search(r"天气|穿|下雨|降温|冷|热", own_text) or scope.venue_id == "yunmicheng":
            if caps.venue_ops == "available":
                allowed_tools.append("weather")
        if caps.social_pulse == "available" and "venue_pulse" not in allowed_tools:
            allowed_tools.append("venue_pulse")

    no_ext = "no_external_search" in partition.control_flags
    ext_search = bool(
        body.allow_external_search
        and not no_ext
        and (wants_experience_search or (wants_guide and (scope.purpose == "interview" or scope.target_company)))
    )
    if ext_search:
        allowed_tools.append("public_search")

    no_save = "no_save" in partition.control_flags or partition.is_hypothetical or partition.for_other_person
    no_learn = no_save or "no_memory_learn" in partition.control_flags
    allow_episode_write = bool(body.save_episode and wants_guide and not no_learn)
    allow_memory_learn = bool(not no_learn and partition.user_fact_text.strip() and wants_guide)

    fast_path = not ext_search and "weather" not in allowed_tools and len(tasks) <= 2

    reasons = []
    if partition.for_other_person:
        reasons.append("FOR_OTHER_PERSON_NO_WRITE")
    if partition.is_hypothetical:
        reasons.append("HYPOTHETICAL_SIMULATION_ONLY")
    if "no_save" in partition.control_flags:
        reasons.append("USER_CONTROL_NO_SAVE")
    if scope.city == "南京" and scope.venue_id is None and NANJING_OTHER_DISTRICTS.search(own_text):
        reasons.append("NANJING_NON_YUNMICHENG_DISTRICT")

    return RouteDecision(
        primary_route=primary_route,
        control_action="NONE",
        tasks=tasks,
        scope=scope,
        capabilities=caps,
        personal_slots=slots,
        missing_required_slots=[],
        confidence_intent=0.92 if len(tasks) >= 1 else 0.65,
        confidence_entity=0.92 if scope.city_known else 0.70,
        execution=ExecutionPolicy(
            allowed_tools=allowed_tools,
            fast_path=fast_path,
            external_search=ext_search,
            allow_episode_write=allow_episode_write,
            allow_memory_learn=allow_memory_learn,
            allow_demo_fallback=False,
            requires_confirmation=wants_social_report,
        ),
        response_mode=response_mode,
        reasons=reasons,
    )
