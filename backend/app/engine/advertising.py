"""广告归一化视图只返回风险类型，绝不向原文导出其索引。"""

import re
import unicodedata

from app.schemas.base import Ad

NEGATIVE_RE = re.compile(r"(?:不要|切勿|千万别|别|勿|禁止|不建议|无需|谨防)(.{0,4})$")
# 只豁免副词间隔。比如“不要怕麻烦加微信”的“怕麻烦”是独立宾语。
ADVERBS = re.compile(r"(?:再|去|轻易|随便|随意|直接|私下|主动|擅自|盲目|随手|乱|尝试)*")
LEAD = re.compile(
    r"(?P<first>(?<![参增])加我|我(?:的)?(?:vx|wx|微信|v信)|私聊我|找我|联系我)"
    r"|(?:添加|加|联系|私聊|找)(?:中介|客服|老师|房东|经纪人)?(?:微信|vx|wx|v信|微讯|v(?![a-z]))"
    r"|(?:扫码|扫二维码)(?:进群|加群|咨询)"
)
PROMO = re.compile(r"包安排|包入住|免审核|免审入住|代办入住|包申请成功")


def scan_lead(text: str) -> Ad:
    status: Ad = "none"
    for clause in re.split(r"[，,。；;！!？?、\r\n]|但是|但|不过|然而|反而", text):
        view = unicodedata.normalize("NFKC", clause).lower()
        view = re.sub(r"[\s\u200b-\u200f\u2060\ufeff]", "", view)
        for match in LEAD.finditer(view):
            negative = NEGATIVE_RE.search(view[:match.start()])
            if negative and ADVERBS.fullmatch(negative[1]):
                if match["first"]:
                    status = "suspected_ad"
                continue
            return "off_platform_lead"
        if PROMO.search(view) and not re.search(r"不要|谨防|切勿|千万别|骗局", view):
            status = "suspected_ad"
    return status
