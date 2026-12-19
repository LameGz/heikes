"""从核验结果建图。提示只包含压缩后的关系，不含原帖、原文断言和个人资格字段。"""

from collections import Counter
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.engine.intent import OCCASION
from app.engine.web_clean import guide_checklist
from app.schemas.cards import PlanResponse
from app.privacy.redaction import mask_pii
from app.schemas.companion import RecalledMemory
from app.schemas.intent import (
    Citation, CompanyIntel, HotelPolicyAdvice, Intent, KGSummary, RolePrepBrief, WeatherSnapshot, WebSearchResult,
)
from app.schemas.route import RoutePlan

EVIDENCE = {"N": "宁青驿站申请说明", "OLD": "历史面试补贴", "E": "补贴整合公告",
            "T": "接驳试运营公告", "S": "南京南站青年之家"}
LIGHTS = {"red": "红灯", "yellow": "黄灯", "green": "绿灯"}
TOPICS = {"housing_policy": "住宿", "subsidy_policy": "补贴", "shuttle_transit": "接驳",
          "commute_estimate": "通勤", "ad_lead": "引流", "subjective_tip": "个人经验", "venue_env": "场地"}


@dataclass(frozen=True)
class Node:
    id: str
    kind: str
    label: str


@dataclass(frozen=True)
class Edge:
    source: str
    relation: str
    target: str


@dataclass
class VisitKG:
    nodes: list[Node]
    edges: list[Edge]
    prompt_context: str
    summary: KGSummary
    guide_tips: list[str]


def _event_weather(weather: WeatherSnapshot) -> str:
    point = weather.event
    if not point:
        return "暂无活动时段预报"
    details = [point.description] if point.description else []
    if point.apparent_temperature is not None:
        details.append(f"体感{point.apparent_temperature:g}℃")
    elif point.temperature_2m is not None:
        details.append(f"气温{point.temperature_2m:g}℃")
    if point.precipitation_probability is not None:
        details.append(f"降水概率{point.precipitation_probability:g}%")
    return "，".join(details) or "暂无活动时段预报"


def _community_site(item: WebSearchResult) -> str | None:
    host = urlsplit(item.url).hostname or ""
    for domain, label in (("nowcoder.com", "牛客"), ("xiaohongshu.com", "小红书")):
        if host == domain or host.endswith("." + domain):
            return label
    return None


def supplement_sources(company: CompanyIntel, web: list[WebSearchResult]) -> CompanyIntel:
    sources = company.sources.copy()
    seen = {source.url for source in sources}
    for item in web:
        if item.category == "company_role" and item.url not in seen:
            sources.append(Citation(title=f"网络经验待核实 · {item.title}", url=item.url))
            seen.add(item.url)
    return company.model_copy(update={"sources": sources})


def build_visit_kg(intent: Intent, company_intel: CompanyIntel, route_plan: RoutePlan,
                   weather_snapshot: WeatherSnapshot, hotel_policy_advice: HotelPolicyAdvice,
                   plan: PlanResponse, web_intel: list[WebSearchResult] | None = None, *,
                   recalled_memories: list[RecalledMemory] | None = None,
                   preferences: list[str] | None = None, role_prep_brief: RolePrepBrief | None = None) -> VisitKG:
    nodes: dict[str, Node] = {}
    edges: list[Edge] = []
    triples, key_relations = [], []

    def node(uid: str, kind: str, label: str) -> str:
        nodes[uid] = Node(uid, kind, label)
        return uid

    def link(src: str, relation: str, dst: str, *, key=False, prompt=True):
        edges.append(Edge(src, relation, dst))
        if prompt:
            triple = f"{nodes[src].label} → {relation} → {nodes[dst].label}"
            triples.append(triple)
            if key:
                key_relations.append(triple)

    event = node("visit", "event", f"{intent.context.event_at:%m月%d日 %H:%M}{OCCASION[intent.purpose]}")
    if company_intel.detected_from_query:
        target = node("company", "company", company_intel.company_name)
        link(event, "目标单位", target, key=True)
        link(target, "业务方向", node("industry", "industry", company_intel.industry))
        if intent.purpose == "interview":
            link(target, "准备建议", node("focus", "advice", company_intel.interview_focus[0]))
        location = "请按邀请函核实，不能推定在云密城" if intent.city_supported else "请按邀请函核实"
        link(target, "到访地点", node("confirm", "advice", location))
    elif intent.purpose == "interview":
        link(event, "未指定单位", node("guide", "advice", company_intel.company_name))
    if intent.target_role:
        link(event, "关注方向", node("role", "role", intent.target_role), key=True)

    # 节点编号仅在本次请求内有效，不向模型传会话号、记录标识或历史活动的精确日期。
    for index, memory in enumerate(recalled_memories or []):
        label = " · ".join(filter(None, (memory.month_key, memory.city, memory.target_company,
                                          memory.target_role, OCCASION[memory.purpose])))
        prior = node(f"episode_{index}", "visit_episode", label)
        link(event, f"历史经历（{memory.match_reason}）", prior, key=True)
        link(prior, "历史经验，仅供复盘", node(f"lesson_{index}", "lesson", memory.reusable_lesson), key=True)
        link(prior, "本次调整", node(f"adjustment_{index}", "advice", memory.applied_adjustment), key=True)
    for index, pref in enumerate(preferences or []):
        link(event, "长期偏好", node(f"preference_{index}", "preference", " ".join(pref.split())), key=True)
    if role_prep_brief and role_prep_brief.source_count:
        prep = node("prep", "role_prep", role_prep_brief.headline)
        link(event, "岗位准备", prep)
        for index, facts in enumerate(role_prep_brief.interview_format):
            link(prep, "未核实的面经", node(f"format_{index}", "interview_format", facts))
        link(prep, "练习方法", node("methods", "advice", "；".join(role_prep_brief.prep_methods)))
        link(prep, "避坑", node("pitfalls", "advice", "；".join(role_prep_brief.pitfalls)))

    dest = node("venue", "place", route_plan.destination)
    link(event, "规划目的地", dest)
    if not intent.city_supported:
        link(dest, "覆盖范围", node("coverage", "scope", route_plan.shuttle_status_label), key=True)
        return VisitKG(list(nodes.values()), edges, "\n".join(triples),
                       KGSummary(node_count=len(nodes), edge_count=len(edges), key_relations=key_relations), [])
    for code, label in EVIDENCE.items():
        node(code, "evidence", f"[{code}]{label}")
    origin = node("origin", "place", route_plan.stations[0].name)
    link(origin, f"估算{route_plan.total_distance_km:g}公里，约{route_plan.estimated_minutes}分钟", dest, key=True)
    transfer = node("transfer", "transit", route_plan.shuttle_status_label)
    link(event, "天隆寺换乘", transfer, key=True)
    link(transfer, "依据", "T")
    link(dest, "活动时段天气", node("weather", "forecast", _event_weather(weather_snapshot)), key=True)
    if any("S" in card.evidence for card in plan.cards.on_arrival.stay):
        link(event, "如经南京南站可咨询", "S")
    else:
        link("S", "适用范围", node("south", "place", "仅经南京南站时参考"))
    stay = hotel_policy_advice.tiers[0]
    link(event, "住宿初筛" if intent.needs_lodging else "无住宿需求", node("stay", "policy", stay.title),
         key=intent.needs_lodging)
    link("stay", "申请条件", "N")
    link("OLD", "已停发，依据", "E")
    budget = node("budget", "policy", hotel_policy_advice.summary)
    link(event, "预算提示", budget, key=intent.asks_policy)
    for source in hotel_policy_advice.tiers[1].evidence:
        if source in EVIDENCE:
            link(budget, "依据", source, prompt=False)

    # 每条断言保留与证据、灯色的对应。模型仅接收按灯色汇总的主题和优先风险。
    counts = Counter(v.light for v in plan.verdicts)
    for light in counts:
        node(light, "verdict", LIGHTS[light])
    topics = {light: [] for light in LIGHTS}
    for claim, verdict in zip(plan.claims, plan.verdicts, strict=True):
        topic = TOPICS[claim.kind]
        uid = node(verdict.claim_id, "claim", f"{verdict.claim_id} {topic}")
        link(event, "核验", uid, prompt=False)
        link(uid, "裁定", verdict.light, prompt=False)
        if not topics[verdict.light] and verdict.light != "green":
            link(uid, LIGHTS[verdict.light], node("action_" + verdict.light, "advice", verdict.action))
        if topic not in topics[verdict.light]:
            topics[verdict.light].append(topic)
        for source in verdict.evidence:
            if source in EVIDENCE:
                link(uid, "依据", source, prompt=False)
    tally = "、".join(f"{label}{counts[color]}条" for color, label in LIGHTS.items())
    link(event, "帖子核验", node("tally", "count", tally if plan.verdicts else "无可核验断言"),
         key=bool(plan.verdicts))
    for color, names in topics.items():
        if names:
            link(color, "涉及", node("topics_" + color, "topics", "、".join(names)))
    if any(v.ad != "none" for v in plan.verdicts):
        link(event, "发现引流风险", node("warning", "advice", "勿私下转账或提供证件"))
    # 网络摘要不作为政策证据，也不参与原帖偏移计算或灯色判断。
    for index, item in enumerate(web_intel or []):
        platform = _community_site(item)
        if platform and item.snippet:
            snippet = mask_pii(item.snippet)[:160]
            label = f"{platform} · {snippet}"
            link(event, "未核实的网络经验", node(f"web_{index}", "web_tip", label))
    tips = guide_checklist(web_intel or [], intent)
    for index, tip in enumerate(tips):
        link(event, "攻略提示，需现场核对", node(f"guide_tip_{index}", "advice", tip), key=True)
    return VisitKG(list(nodes.values()), edges, "\n".join(triples),
                   KGSummary(node_count=len(nodes), edge_count=len(edges), key_relations=key_relations), tips)
