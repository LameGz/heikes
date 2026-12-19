"""在用户已脱敏的原始码点上校验候选断言，拒绝未被原句支持的字段。"""

import re

from app.privacy.redaction import FULLWIDTH, mask_pii
from app.schemas.claim import ExtractedClaim

NUMBER = r"\d+(?:\.\d+)?|[零〇一二两三四五六七八九十百千]+"
DIGITS = {char: i for i, char in enumerate("零一二三四五六七八九")} | {"〇": 0, "两": 2}
WEIGHTS = {"十": 10, "百": 100, "千": 1000}
UNITS = {"day": "天", "time": "次", "CNY": "元", "minute": "分钟", "CNY_month": "元"}
KIND_PATTERNS = {
    "housing_policy": r"住|驿站|租|房|床位|类站",
    "subsidy_policy": r"补贴|报销|补助",
    "shuttle_transit": r"接驳|专线",
    "commute_estimate": r"地铁|公交|巴士|步行|走路|通勤|直达|换乘|分钟",
    "ad_lead": r"微信|微\s*信|[vw]x|v信|私聊|联系|找我|加我",
    "subjective_tip": r"面试|穿|建议|感觉|体验|参赛|参会",
    "venue_env": r"环境|入口|大楼|园区|楼|场地",
}
PREDICATES = {
    "housing_policy": {"stay", "applications", "eligibility", "price"},
    "subsidy_policy": {"benefit"},
    "shuttle_transit": {"service", "frequency", "price"},
    "commute_estimate": {"duration", "direct"},
    "ad_lead": {"contact"},
    "subjective_tip": {"opinion"},
    "venue_env": {"environment"},
}
PREDICATE_PATTERNS = {
    "direct": r"直达|换乘", "frequency": r"天天|每日|每天|工作日|每周|班次|周末",
    "duration": r"分钟|小时", "price": r"租|价格|收费|元|免费",
    "stay": r"住|驿站|床位|类站", "applications": r"申请|次数|次",
}
MODES = {"metro": "地铁", "transit": "公交|巴士", "walk": "步行|走路", "shuttle": "接驳|专线"}
SCOPES = {
    "annual": "全年|每年|年度|累计|一年|年限", "single": "单次|一次|每次",
    "continuous": "连续|随便|连住", "daily": "每天|每日|天天|周末也",
    "workday": "工作日", "historical": r"曾|当时|以前|历史|往年|20\d{2}\s*年",
}
ALIASES = {"南京南站": "南京南", "天隆寺站": "天隆寺", "天隆寺地铁站": "天隆寺"}


def chinese_number(text: str) -> float:
    if re.fullmatch(r"\d+(?:\.\d+)?", text):
        return float(text)
    if all(c in DIGITS for c in text):
        return float("".join(str(DIGITS[c]) for c in text))
    total, digit = 0, 0
    for char in text:
        if char in DIGITS:
            digit = DIGITS[char]
        elif char in WEIGHTS:
            total += (digit or 1) * WEIGHTS[char]
            digit = 0
    return total + digit


def number_supported(value: float | None, quote: str) -> bool:
    if value is None:
        return True
    return any(chinese_number(m[0]) == value for m in re.finditer(NUMBER, quote.translate(FULLWIDTH)))


def validate_claim_with_reason(
    claim: ExtractedClaim, text: str,
) -> tuple[ExtractedClaim | None, str | None]:
    if (claim.end > len(text) or claim.start >= claim.end
            or text[claim.start:claim.end] != claim.quote):
        start = text.find(claim.quote)
        if start == -1 or start != text.rfind(claim.quote):
            return None, "QUOTE_MISMATCH"
        claim = claim.model_copy(update={"start": start, "end": start + len(claim.quote)})

    quote = claim.quote.translate(FULLWIDTH)
    if not number_supported(claim.value, quote):
        return None, "UNSUPPORTED_NUMBER"
    for place, reason in ((claim.origin, "UNSUPPORTED_ORIGIN"),
                          (claim.destination, "UNSUPPORTED_DESTINATION")):
        if place:
            normalized = place.translate(FULLWIDTH)
            if normalized not in quote and ALIASES.get(normalized, normalized) not in quote:
                return None, reason
    if not re.search(KIND_PATTERNS[claim.kind], quote, re.I):
        return None, "UNSUPPORTED_KIND"
    if (claim.predicate not in PREDICATES[claim.kind] or
            not re.search(PREDICATE_PATTERNS.get(claim.predicate, ""), quote, re.I)):
        return None, "UNSUPPORTED_PREDICATE"
    if claim.value is not None and claim.unit:
        pattern = rf"({NUMBER})\s*{UNITS[claim.unit]}"
        matches = any(chinese_number(m[1]) == claim.value for m in re.finditer(pattern, quote))
        if not matches and not (claim.unit == "CNY_month" and re.search("月租|租金|房租", quote)):
            return None, "UNSUPPORTED_UNIT"
    if claim.time_limit and claim.time_limit.translate(FULLWIDTH) not in quote:
        return None, "UNSUPPORTED_TIME_LIMIT"
    if any(c.translate(FULLWIDTH) not in quote for c in claim.conditions):
        return None, "UNSUPPORTED_CONDITION"
    if claim.mode and not re.search(MODES[claim.mode], quote):
        return None, "UNSUPPORTED_MODE"
    if claim.scope in SCOPES and not re.search(SCOPES[claim.scope], quote):
        return None, "UNSUPPORTED_SCOPE"
    if claim.polarity == "affirm" and re.search(
        r"不(?:能|可|再|是|直达|提供|免费)|没有|无法|禁止|不要|千万别|切勿", quote
    ):
        return None, "UNSUPPORTED_POLARITY"
    if mask_pii(claim.subject) != claim.subject or re.search(r"https?://|www\.", claim.subject, re.I):
        return None, "UNSUPPORTED_SUBJECT"
    return claim, None


def validate_claim(claim: ExtractedClaim, text: str) -> ExtractedClaim | None:
    return validate_claim_with_reason(claim, text)[0]
