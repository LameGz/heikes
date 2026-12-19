"""只把等长码点映射用于 PII 识别，脱敏后的文本可按原偏移切片。"""

import re

# 全角 ASCII 与半角逐码点一一对应，不更改组合字符和表情长度。
FULLWIDTH = str.maketrans({chr(i): chr(i - 0xFEE0) for i in range(0xFF01, 0xFF5F)})
SPACE = r"[\s\u200b-\u200f\u2060\ufeff]*"
SEP = r"[\s.\-\u200b-\u200f\u2060\ufeff]*"
PHONE = re.compile(r"(?<!\d)(?:\+?86" + SEP + r")?1" + SEP + r"[3-9]" + (SEP + r"\d") * 9 + r"(?!\d)")
WECHAT = re.compile(
    rf"(?:微{SPACE}信|[wv]{SPACE}x|v{SPACE}信|wechat|weixin|加{SPACE}v)"
    rf"{SPACE}(?:号|账号|id)?{SPACE}(?:是|为)?{SPACE}[:=]?{SPACE}"
    rf"(?P<handle>[a-z0-9](?:{SPACE}[a-z0-9_-]){{3,}})",
    re.I,
)
WXID = re.compile(r"wxid_[a-z0-9_-]+", re.I)
EMAIL = re.compile(r"[\w.+-]+@[a-z0-9.-]+\.[a-z]{2,}", re.I | re.ASCII)
LANDLINE = re.compile(r"(?<!\d)0\d{2,3}[- ]?\d{7,8}(?!\d)")
QQ = re.compile(r"qq(?:群|号)?\s*[:=]?\s*(?P<handle>\d{5,12})", re.I)


def mask_pii(text: str) -> str:
    view = text.translate(FULLWIDTH)
    output = list(text)
    for pattern, group in ((PHONE, 0), (WECHAT, "handle"), (WXID, 0), (EMAIL, 0),
                           (LANDLINE, 0), (QQ, "handle")):
        for match in pattern.finditer(view):
            start, end = match.span(group)
            output[start:end] = "＊" * (end - start)
    return "".join(output)


def redact_experience(text: str) -> tuple[str, bool]:
    safe = mask_pii(text)
    if safe == text:
        return safe, False
    # 删除联系信息后须仍有独立的现场描述，避免仅留下掩码和联系方式标签。
    remainder = re.sub(
        r"(?i)(?:我的|本人|联系)?(?:电话|手机|微信|vx|wx|wechat|weixin|v信|qq|邮箱)(?:号码?|账号)?(?:是|为)?",
        "", safe.translate(FULLWIDTH),
    )
    if len(re.findall(r"[a-zA-Z0-9\u4e00-\u9fff]", remainder)) < 5:
        raise ValueError("PII_DETECTED")
    return safe, True
