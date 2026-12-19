"""用相同的核验结果生成初次、重算与增强三种响应的行动卡。"""

from math import ceil

from app.providers.observations import WeatherObservation
from app.schemas.cards import ActionCardBundle, Card
from app.schemas.claim import ExtractedClaim
from app.schemas.policy import Catalog
from app.schemas.verdict import VerificationVerdict
from app.schemas.visit import VisitContext

from .calendar import check_shuttle
from .eligibility import check_eligibility
from .outfit import outfit, packing
from .rules import rule
from .verify import Routes, derive_light, describe


def build_cards(context: VisitContext, catalog: Catalog, claims: list[ExtractedClaim],
                verdicts: list[VerificationVerdict], *, routes: Routes | None = None,
                weather: WeatherObservation = WeatherObservation()) -> ActionCardBundle:
    bundle = ActionCardBundle()
    before, arrival, day = bundle.before_departure, bundle.on_arrival, bundle.interview_day
    first_visit = context.eligibility.first_visit is True
    pairs = list(zip(claims, verdicts, strict=True))
    stay_ids = [v.claim_id for c, v in pairs if c.kind == "housing_policy" and c.predicate != "price"]
    shuttle_ids = [v.claim_id for c, v in pairs if c.kind == "shuttle_transit"]
    if context.needs_lodging:
        fit = check_eligibility(context, catalog)
        pool = rule(catalog, "NQ")
        text = describe(fit.reasons) + "。"
        if fit.max_days_this_request is not None:
            text += f"按年度用量，本次额度上限为 {fit.max_days_this_request} 天。"
        before.stay.append(Card(
            id="lodging", code="HOUSING_SCREENING", title="宁青驿站资格初筛",
            detail=text, action=pool.data.entry, evidence=pool.sources, claim_ids=stay_ids,
            light=derive_light("verified", fit.fit),
        ))
        area = rule(catalog, "AREA")
        arrival.stay.append(Card(
            id="area", code="COMPARE_AREAS", title="比选落脚区域",
            detail="，".join(area.data.items) + "。", evidence=area.sources,
        ))
    if first_visit or context.arrival_hub in ("南京南", "南京南站"):
        south = rule(catalog, "SOUTH")
        arrival.stay.insert(0, Card(
            id="south", code="SOUTH_STATION_GUIDE", title="南京南站 · 青年之家",
            detail=("首次来宁，如经南京南站可先咨询。" if first_visit else "") + "、".join(south.data.items),
            evidence=south.sources,
        ))

    before.travel.append(Card(
        id="arrival-route", code="CHECK_ARRIVAL", title="核对抵达和活动时间",
        detail="按邀请函确认云密城楼栋，预留出站、换乘、步行时间。",
    ))
    personal = (routes or {}).get((context.arrival_hub, "云密城"))
    if personal and personal.status == "ok" and personal.duration_seconds:
        arrival.travel.append(Card(
            id="transit-estimate", code="ROUTE_ESTIMATE", title="抵达点至云密城",
            detail=f"常规公交路线预计约 {ceil(personal.duration_seconds / 60)} 分钟，临行请复查班次。",
        ))
    elif personal and personal.reason == "AMBIGUOUS_PLACE":
        arrival.travel.append(Card(
            id="place", code="AMBIGUOUS_PLACE", title="确认具体站点",
            detail="地名对应多个地点，暂不估算通勤时间。", light="yellow",
        ))
    shuttle = check_shuttle(context.boarding_at, catalog)
    if shuttle.fit == "applicable":
        line = rule(catalog, "AI").data
        day.travel.append(Card(
            id="shuttle", code="SHUTTLE_CANDIDATE", title="可考虑软件谷免费接驳",
            detail=f"{line.origin} → {line.alight}，再步行至{line.destination}。{describe(shuttle.reasons)}。",
            claim_ids=shuttle_ids, evidence=shuttle.evidence, light="green",
        ))
    else:
        day.travel.append(Card(
            id="regular", code="USE_REGULAR_TRANSIT", title="改查常规公共交通",
            detail=f"{describe(shuttle.reasons)}，请查询地铁、公交换乘和步行路线。",
            claim_ids=shuttle_ids, evidence=shuttle.evidence, light="yellow",
        ))

    wear = rule(catalog, "WEAR")
    before.wear.append(Card(
        id="packing", code="PACK_FOR_EVENT", title="出发前备齐物品",
        detail="、".join(packing(context.purpose, wear.data)), evidence=wear.sources,
    ))
    day.wear.append(Card(
        id="outfit", code=weather.reason or "EVENT_OUTFIT", title="当天穿搭与随身物品",
        detail="。".join(outfit(context.purpose, wear.data, weather)) + "。", evidence=wear.sources,
    ))
    gate = rule(catalog, "GATE")
    day.avoid.append(Card(
        id="entrance", code="FIRST_VISIT" if first_visit else "CHECK_ENTRANCE",
        title="提前确认入口与登记", evidence=gate.sources,
        detail="。".join(gate.data.items if first_visit else gate.data.items[:1]) + "。",
    ))
    for claim, verdict in pairs:
        if verdict.light == "green":
            continue
        before.avoid.append(Card(
            id=f"risk-{verdict.claim_id}", code=verdict.reasons[0],
            title="留意站外引流" if verdict.ad != "none" else (
                "政策已停止" if verdict.fact == "expired" else "核对原帖说法"
            ),
            detail=verdict.action, light=verdict.light, action=verdict.action,
            evidence=verdict.evidence, claim_ids=[verdict.claim_id],
        ))
    return bundle
