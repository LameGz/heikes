"""核验仅依赖固定规则、脱敏断言以及可选的结构化观测值。"""

import re
from collections.abc import Mapping

from app.providers.observations import RouteObservation
from app.schemas.base import Ad, Fact, Fit, Light
from app.schemas.claim import ExtractedClaim
from app.schemas.policy import Catalog
from app.schemas.verdict import VerificationVerdict
from app.schemas.visit import VisitContext

from .advertising import scan_lead
from .calendar import check_shuttle
from .commute import check_commute
from .eligibility import check_eligibility
from .rules import SHANGHAI, rule

Routes = Mapping[tuple[str, str], RouteObservation]

REASON_TEXT = {
    "NO_LODGING_NEEDED": "本次不需要住宿",
    "WORK_NOT_MET": "仅适用于来宁求职或入职",
    "GRADUATE_NOT_MET": "学历、年龄或毕业年限不符合普通通道条件",
    "NO_HOME_NOT_MET": "本人或家庭在宁已有住所",
    "LEFT_NOT_MET": "南京高校毕业生需已毕业离校",
    "CHECK_WORK": "补充求职或入职情况",
    "CHECK_GRADUATE": "核对学历、年龄与毕业年限",
    "CHECK_NO_HOME": "确认本人及家庭在宁住房情况",
    "CHECK_LEFT": "确认是否南京高校及毕业离校情况",
    "MISSING_CHECK_IN": "补充入住日期",
    "MISSING_STAY_DAYS": "补充入住天数",
    "MISSING_TIER": "选择驿站类别",
    "MISSING_QUOTA": "补充当年申请次数和两类站已住天数",
    "QUOTA_YEAR_MISMATCH": "按入住年份重新核对用量",
    "APPLICATION_LIMIT_REACHED": "当年申请次数已用完",
    "QUOTA_EXHAUSTED": "当年共享额度已用完",
    "QUOTA_EXCEEDED": "申请天数超过剩余额度",
    "SINGLE_LIMIT_EXCEEDED": "超过单次入住上限",
    "DOCTORAL_CONFIRMATION": "博士生请向官方确认特殊通道",
    "ELIGIBILITY_MET": "初筛符合，床位与审批结果以官方为准",
    "NON_WORKDAY": "非工作日",
    "OFF_PEAK": "非高峰时段",
    "CHECK_CALENDAR": "调休或缺少日历，需核实班次",
    "MISSING_BOARDING": "未填到达上车点的时间",
    "BEFORE_START": "尚未开通",
    "SERVICE_EXPIRED": "已过服务期",
    "IN_WINDOW": "符合工作日高峰时段，试运营班次以现场为准",
}


def describe(reasons: list[str]) -> str:
    return "，".join(REASON_TEXT.get(code, code) for code in reasons)


def derive_light(fact: Fact, fit: Fit, ad: Ad = "none") -> Light:
    if ad == "off_platform_lead" or fact in ("expired", "conflict") or fit == "not_applicable":
        return "red"
    if ad == "none" and fact == "verified" and fit == "applicable":
        return "green"
    return "yellow"


def _verdict(claim_id: str, claim: ExtractedClaim, fact: Fact, fit: Fit, reasons: list[str],
             action: str, evidence: list[str] | None = None) -> VerificationVerdict:
    ad = scan_lead(claim.quote)
    return VerificationVerdict(
        claim_id=claim_id, fact=fact, fit=fit, ad=ad, light=derive_light(fact, fit, ad),
        evidence=evidence or [], reasons=reasons, action=action,
    )


def verify_housing(claim_id: str, claim: ExtractedClaim, ctx: VisitContext,
                   catalog: Catalog) -> VerificationVerdict:
    if claim.predicate == "price":
        return _verdict(claim_id, claim, "needs_check", "unknown", ["VERIFY_PRICE"],
                        "核对房源、合同和全部费用，不向陌生人预付定金。")
    nq = rule(catalog, "NQ")
    a, b = rule(catalog, "A").data, rule(catalog, "B").data
    fit = check_eligibility(ctx, catalog)
    text = re.sub(r"\s", "", claim.quote)
    tier = a if re.search(r"一类|[AaＡａ]类|1类", text) else (
        b if re.search(r"二类|[BbＢｂ]类|2类", text) else None
    )
    if not (tier or re.search(r"宁青|驿站", text)):
        return _verdict(claim_id, claim, "needs_check", "unknown", ["CHECK_LODGING"],
                        "先核对住宿项目名称，普通住宿不能直接套用驿站政策。")
    fact: Fact = "verified"
    reasons = []
    if re.search(r"随便|无条件|不看资格|不限资格|人人都|免审核|不限(?:入住|申请)?(?:次|天数)|无限住", text):
        reasons.append("ELIGIBILITY_REQUIRED")
    if claim.predicate == "applications":
        if claim.value is not None and claim.value > nq.data.max_apps:
            reasons.append("APPLICATION_LIMIT_EXCEEDED")
        elif claim.value is None:
            fact = "needs_check"
    elif claim.predicate == "stay" and claim.value is not None:
        annual = claim.scope == "annual"
        limit = ((tier or b).annual if annual else (tier or b).single)
        if claim.value > limit:
            reasons.append("ANNUAL_LIMIT_EXCEEDED" if annual else "SINGLE_LIMIT_EXCEEDED")
        elif tier is None and claim.value > (a.annual if annual else a.single):
            fact = "needs_check"
    elif claim.predicate == "eligibility" or not re.search("免费|求职|入职", text):
        fact = "needs_check"
    if reasons:
        fact = "conflict"
    if claim.polarity in ("deny", "warning", "uncertain"):
        fact, reasons = "needs_check", ["CHECK_POLICY_WORDING"]
    if fact == "conflict":
        action = (f"须符合资格。一类单次最多{a.single}天、全年{a.annual}天，二类单次最多{b.single}天、"
                  f"全年{b.annual}天。两类共用年度额度和{nq.data.max_apps}次申请。")
    elif fact == "needs_check":
        action = "请向官方核对驿站类别、单次天数和年度额度。"
        reasons = reasons or ["CHECK_POLICY_WORDING"]
    else:
        action = describe(fit.reasons) + "。"
    if not reasons or fit.fit != "applicable":
        reasons.extend(fit.reasons)
    return _verdict(claim_id, claim, fact, fit.fit, reasons, action, nq.sources)


def verify_subsidy(claim_id: str, claim: ExtractedClaim, ctx: VisitContext,
                   catalog: Catalog) -> VerificationVerdict:
    cash = rule(catalog, "CASH")
    text = re.sub(r"\s", "", claim.quote)
    if re.search(r"酒店|宾馆|民宿|房费|住宿费", text) and "报销" in text:
        return _verdict(claim_id, claim, "needs_check", "unknown", ["CHECK_HOTEL_REIMBURSEMENT"],
                        "自订酒店未见南京市级普惠报销。订房前请向 HR 或主办方确认限额和发票要求。",
                        [*rule(catalog, "NQ").sources, *cash.sources, "G"])
    if re.search(r"租房|住房|购房|创业|人才安居|餐补|住宿补贴|生活补贴|就业补贴", text):
        return _verdict(claim_id, claim, "needs_check", "unknown", ["CHECK_BENEFIT"],
                        "补贴名称与原面试补贴不同，请确认具体项目及其申请条件。")
    if re.search(r"(?:企业|公司|单位|雇主|用人方).{0,8}(?:自行|自费|自己|报销|发放|提供)|报销.{0,8}交通", text):
        return _verdict(claim_id, claim, "needs_check", "unknown", ["EMPLOYER_BENEFIT"],
                        "请向用人单位确认报销条件和所需凭证。")
    if claim.value != cash.data.yuan or claim.polarity in ("deny", "warning"):
        return _verdict(claim_id, claim, "needs_check", "unknown", ["CHECK_BENEFIT"],
                        "核对补贴名称和发放主体，勿将旧公告当作当前申请依据。", cash.sources)
    historical = re.search(r"2024年?|当时|曾经|曾有|以前有", text)
    if historical and not re.search(r"现在还|目前仍|至今|仍可|还能领|202[5-9]年", text):
        return _verdict(claim_id, claim, "verified", "not_applicable", ["HISTORICAL_ONLY"],
                        "这是历史政策记录，不能作为本次可领福利。", cash.sources)
    if cash.until and ctx.event_at.astimezone(SHANGHAI).date() >= cash.until:
        return _verdict(claim_id, claim, "expired", "not_applicable", ["POLICY_STOPPED"],
                        f"原面试补贴已于 {cash.until} 停止，不要将其计入本次预算。", cash.sources)
    return _verdict(claim_id, claim, "verified", "conditional", ["CHECK_BENEFIT"],
                    "活动在停止日期前，请对照原通知核实当时的申请条件。", cash.sources)


def verify_shuttle(claim_id: str, claim: ExtractedClaim, ctx: VisitContext,
                   catalog: Catalog) -> VerificationVerdict:
    shuttle = check_shuttle(ctx.boarding_at, catalog)
    line = rule(catalog, "AI").data
    identified = claim.origin or re.search("软件谷|天隆寺|云密城|镜界", claim.quote)
    if (not identified or (claim.origin and claim.origin not in line.origin and claim.origin != "天隆寺站")
            or (claim.destination and claim.destination not in (line.alight, line.destination))):
        return _verdict(claim_id, claim, "needs_check", "unknown", ["CHECK_LINE"],
                        "地点与已核实专线不一致，请另查线路。", shuttle.evidence)
    if claim.predicate == "frequency" and claim.scope == "daily" and claim.polarity == "affirm":
        return _verdict(claim_id, claim, "conflict", shuttle.fit, ["NOT_DAILY"],
                        "专线仅在工作日高峰时段试运营，不能按每天都有车安排行程。", shuttle.evidence)
    if (claim.polarity != "affirm" or
            (claim.predicate == "frequency" and claim.scope != "workday") or
            (claim.predicate == "price" and claim.value != line.fare_cny)):
        return _verdict(claim_id, claim, "needs_check", shuttle.fit, ["CHECK_LINE"],
                        "请按运营公告及现场班次确认。", shuttle.evidence)
    action = describe(shuttle.reasons)
    if shuttle.fit != "applicable":
        action += "，请改查常规公共交通"
    return _verdict(claim_id, claim, "verified", shuttle.fit, shuttle.reasons,
                    action + "。", shuttle.evidence)


def verify_claims(claims: list[ExtractedClaim], context: VisitContext, catalog: Catalog,
                  routes: Routes | None = None) -> list[VerificationVerdict]:
    verdicts = []
    for index, claim in enumerate(claims, 1):
        cid = f"c{index:03d}"
        if claim.kind == "housing_policy":
            verdict = verify_housing(cid, claim, context, catalog)
        elif claim.kind == "subsidy_policy":
            verdict = verify_subsidy(cid, claim, context, catalog)
        elif claim.kind == "shuttle_transit":
            verdict = verify_shuttle(cid, claim, context, catalog)
        elif claim.kind == "commute_estimate":
            route = (routes or {}).get((claim.origin, claim.destination))
            result = check_commute(claim, route)
            action = {
                "MISSING_ORIGIN": "原帖未说明起点，无法核实通勤时间或直达说法。",
                "MISSING_DESTINATION": "缺少终点，需先确认目的地。",
                "AMBIGUOUS_PLACE": "地名对应多个地点，请先确认具体站点。",
                "TRANSFER_REQUIRED": "该路线需要换乘，请核对换乘站和步行距离。",
            }.get(result.reason, "请临行查询实际班次和换乘时间。")
            if result.estimate_minutes:
                label = "实测" if result.basis == "field_observation" else "预计"
                action = f"{label}约 {result.estimate_minutes} 分钟。{action}"
            verdict = _verdict(cid, claim, result.fact, "unknown", [result.reason], action)
        elif claim.kind == "ad_lead":
            ad = scan_lead(claim.quote)
            reason = "LEAD_WARNING" if ad == "none" else ad.upper()
            verdict = _verdict(cid, claim, "needs_check", "unknown", [reason],
                               "请走官方渠道，不向陌生人提供证件或付款。")
        else:
            verdict = _verdict(cid, claim, "needs_check", "unknown", ["PERSONAL_EXPERIENCE"],
                               "个人体验仅供参考，请以邀请函和现场通知为准。", ["G"])
        verdicts.append(verdict)
    return verdicts
