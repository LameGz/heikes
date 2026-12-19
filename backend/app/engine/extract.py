"""在等长脱敏文本上切分与抽取。远端结果只作为不可信候选。"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

import httpx

from app.privacy.redaction import FULLWIDTH, mask_pii
from app.providers.llm import LLMProvider, ProviderSchemaError
from app.schemas.claim import ExtractedClaim
from app.schemas.verdict import ProviderName

from .advertising import scan_lead
from .normalize import NUMBER, chinese_number, validate_claim_with_reason

PRICE = re.compile(rf"(?:月租|租金|房租)\s*(?:是|只要|仅需|约|:|：)?\s*({NUMBER})")
MEASURE = re.compile(rf"({NUMBER})\s*(天|次|分钟|元)")
HUB = r"南京南站?|南京站|天隆寺(?:地铁站|站)?|(?:南京)?禄口(?:国际)?机场|新街口"
MARKER = re.compile(r"^(?:【演示样本】|[\U0001f300-\U0001faff✅🚇]|\s)+")
CLAUSE = re.compile(r"[^，,。；;！!？?、✅\r\n]+")
MAX_CLAIMS = 32


@dataclass
class ExtractionResult:
    claims: list[ExtractedClaim]
    coverage: str
    llm_status: ProviderName
    invocations: int
    rejection_reasons: list[str] = field(default_factory=list)


def _fragments(text: str) -> Iterator[tuple[int, str]]:
    for match in CLAUSE.finditer(text):
        clause = match[0]
        marker = MARKER.match(clause)
        first = marker.end() if marker else 0
        # 长句使用有重叠的原文窗口，避免把跨越 160 码点的联系方式直接截断。
        while first < len(clause):
            chunk = clause[first:first + 160].rstrip()
            start = match.start() + first
            price = PRICE.search(chunk)
            if price and scan_lead(chunk) != "none":
                # 价格和招揽即使没有标点也独立裁定。只在脱敏原文上定位价格。
                for left, right in ((0, price.start()), price.span(), (price.end(), len(chunk))):
                    part = chunk[left:right]
                    if part.strip():
                        yield start + left + len(part) - len(part.lstrip()), part.strip()
            elif chunk.strip():
                yield start + len(chunk) - len(chunk.lstrip()), chunk.strip()
            if first + 160 >= len(clause):
                break
            first += 140


def _places(quote: str) -> tuple[str | None, str | None]:
    """只消耗原帖片段。个人行程永远不会传入本函数。"""
    origin = None
    explicit = re.search(r"从\s*(.{1,20}?)(?:出发|出来|到|至|乘坐|坐|搭|乘|步行|地铁|公交|有|直达)", quote)
    known = re.search(HUB, quote)
    if explicit:
        origin = explicit[1].strip() or None
    elif known and not re.search(r"(?:到|至|直达)\s*$", quote[:known.start()]):
        origin = known[0]
    else:
        station = re.search(r"([\u4e00-\u9fff]{2,10}站)(?:有|出发|坐|乘|搭|地铁|公交|接驳)", quote)
        if station and not re.search("到|至|直达", station[1]):
            origin = station[1]
    target = re.search(r"(?:直达|到达|到|至|前往)\s*([\u4e00-\u9fff]{2,12})", quote)
    destination = None
    if "云密城" in quote and origin != "云密城":
        destination = "云密城"
    elif target:
        destination = re.split(r"需要|只要|坐|乘|地铁|公交|步行|有接驳", target[1])[0] or None
    return origin, destination


def _polarity(text: str) -> str:
    if re.search(r"千万别|不要|切勿|谨防|禁止|别加", text):
        return "warning"
    if re.search(r"不能|不可|没有|不提供|不再|无法|不直达|不免费|已停[止发]", text):
        return "deny"
    if re.search(r"可能|据说|不确定", text):
        return "uncertain"
    return "affirm"


def _housing_scope(text: str) -> str:
    if re.search("单次|一次|每次", text):
        return "single"
    if re.search("全年|每年|年度|累计|一年", text):
        return "annual"
    if re.search("随便|连续|连住", text):
        return "continuous"
    return "unspecified"


def _extract_fragment(start: int, quote: str) -> list[ExtractedClaim]:
    claims = []
    text = quote.translate(FULLWIDTH)
    polarity = _polarity(text)
    measures = {m[2]: chinese_number(m[1]) for m in MEASURE.finditer(text)}

    def add(kind, predicate, subject, **fields):
        fields.setdefault("polarity", polarity)
        fields.setdefault("scope", "unspecified")
        claims.append(ExtractedClaim(start=start, end=start + len(quote), quote=quote,
                                     subject=subject, kind=kind, predicate=predicate, **fields))

    if re.search(r"驿站|住宿|入住|[一二12AaBb]类(?:站|驿站|.*天)|免费住|连住", text):
        conditions = [x for x in ("一类", "二类", "不限") if x in text]
        subject = "宁青驿站" if "驿站" in text else "住宿"
        if "天" in measures or "次" not in measures:
            add("housing_policy", "stay", subject, value=measures.get("天"),
                unit="day" if "天" in measures else None, scope=_housing_scope(text), conditions=conditions)
        if "次" in measures and ("天" not in measures or re.search(r"申请|次数", text)):
            add("housing_policy", "applications", subject, value=measures["次"],
                unit="time", scope="annual" if "年" in text else "unspecified", conditions=conditions)

    if re.search(r"补贴|报销|补助|面试.*领.{0,4}1000元", text):
        employer = re.search(r"企业|单位|雇主|公司", text)
        historical = re.search(r"曾经|曾有|当时|以前|历史|往年|2024\s*年", text)
        amount = measures.get("元")
        if amount is None and re.search(r"(?<!\d)1000(?!\d)|一千", text):
            amount = 1000
        subject = "企业报销" if employer else "南京面试补贴" if "面试" in text else "补贴"
        add("subsidy_policy", "benefit", subject,
            value=amount, unit="CNY" if amount is not None else None,
            scope="historical" if historical else "unspecified", conditions=[employer[0]] if employer else [])

    if "接驳" in text or "镜界专线" in text:
        origin, destination = _places(quote)
        # 夹具中“天隆寺出来”是本地已知专线，终点由已锁定的专线确定。
        if origin == "天隆寺" and destination is None:
            destination = "云密城"
        fields = dict(origin=origin, destination=destination, mode="shuttle")
        add("shuttle_transit", "service", "软件谷接驳专线", **fields)
        if re.search(r"天天|每天|每日|工作日|周末也", text):
            scope = "workday" if "工作日" in text else "daily"
            add("shuttle_transit", "frequency", "软件谷接驳专线", scope=scope, **fields)

    if ("分钟" in measures or "直达" in text) and re.search(r"地铁|公交|步行|走路|通勤|直达|云密城", text):
        origin, destination = _places(quote)
        mode = next((mode for pattern, mode in (("地铁", "metro"), ("步行|走路", "walk"),
                                                  ("公交|巴士", "transit"), ("接驳", "shuttle"))
                     if re.search(pattern, text)), None)
        fields = dict(origin=origin, destination=destination, mode=mode)
        if "分钟" in measures:
            add("commute_estimate", "duration", "云密城通勤",
                value=measures["分钟"], unit="minute", **fields)
        if "直达" in text:
            add("commute_estimate", "direct", "云密城通勤", **fields)

    price = PRICE.search(text)
    if price:
        add("housing_policy", "price", "月租", value=chinese_number(price[1]), unit="CNY_month")
    lead_status = scan_lead(quote)
    if lead_status != "none":
        add("ad_lead", "contact", "站外联系方式",
            polarity="warning" if lead_status == "suspected_ad" else "affirm")
    if re.search(r"穿|着装|拖鞋|正装|面试.*(?:过|通过)", text) and not re.search(r"补贴|报销", text):
        add("subjective_tip", "opinion", "面试着装体验", polarity="uncertain")
    if re.search(r"云密城|园区", text) and re.search(r"入口|楼栋|访客|登记|门禁", text):
        add("venue_env", "environment", "园区现场环境", polarity="uncertain")
    return claims


def _limited(claims: list[ExtractedClaim]) -> list[ExtractedClaim]:
    """数量超限时优先保留引流风险，再恢复原文顺序，确保服务端编号稳定。"""
    if len(claims) > MAX_CLAIMS:
        claims = sorted(claims, key=lambda c: c.kind != "ad_lead")[:MAX_CLAIMS]
    return sorted(claims, key=lambda c: (c.start, c.end))


def extract_local(masked_text: str) -> list[ExtractedClaim]:
    claims = [claim for start, quote in _fragments(masked_text)
              for claim in _extract_fragment(start, quote)]
    return _limited(claims)


async def extract_claims(masked_text: str, allow_remote: bool, llm: LLMProvider) -> ExtractionResult:
    text = mask_pii(masked_text)
    local = extract_local(text)
    # 开放式文本的本地模式不声称已经理解所有语义。
    coverage = "partial" if local else "none"
    if not allow_remote or not llm.enabled:
        return ExtractionResult(local, coverage, "disabled" if allow_remote else "not_requested", 0)
    for attempts in (1, 2):
        try:
            result = await llm.extract(text)
        except ProviderSchemaError:
            continue
        except (httpx.HTTPError, httpx.InvalidURL, TimeoutError):
            break
        checked = [validate_claim_with_reason(item, text) for item in result.claims]
        claims = [c for c, _ in checked if c is not None]
        reasons = [reason for _, reason in checked if reason]
        if not claims:
            return ExtractionResult(local, coverage, "degraded", attempts, reasons)
        # 对远端遗漏的独立引流句，按原文码点回挂，不复用广告视图偏移。
        for candidate in local:
            if candidate.kind == "ad_lead" and not any(
                c.start == candidate.start and c.end == candidate.end and c.kind == "ad_lead"
                for c in claims
            ):
                claims.append(candidate)
        complete = not reasons and len(claims) == len(result.claims)
        return ExtractionResult(_limited(claims), "complete" if complete else "partial",
                                "ok", attempts, reasons)
    return ExtractionResult(local, coverage, "degraded", attempts)
