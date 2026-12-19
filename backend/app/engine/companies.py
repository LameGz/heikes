"""名称只取自用户原话。目录记录公开业务和办公区域，面试准备均为编辑建议。"""

import re
from dataclasses import dataclass

from app.cities import CITY
from app.schemas.intent import Citation


@dataclass(frozen=True)
class Profile:
    aliases: tuple[str, ...]
    industry: str
    location: str
    focus: str
    sources: tuple[Citation, ...]
    distance_km: float | None = None


VALLEY = Citation(title="南京市政府 · 软件大道沿线企业",
                  url="https://www.nanjing.gov.cn/zgnjsjb/jrtt/202503/t20250321_5100418.html")
RESEARCH = Citation(title="雨花台区政府 · 华为南研所与中兴通讯南研中心",
                    url="https://www.njyh.gov.cn/ywdt/gnzx/202512/t20251205_5707225.html")
CAMPUS = Citation(title="雨花台区政府 · 云密城园区地址",
                  url="https://www.njyh.gov.cn/ywdt/wsgs/202510/t20251028_5677534.html")
AVENUE = "南京市雨花台区软件大道沿线"
PROFILES = (
    Profile(("华为南研所", "华为南京研究所", "华为技术有限公司", "华为技术", "华为", "Huawei"),
            "云计算、鸿蒙生态与人工智能应用", AVENUE, "准备一个系统性能优化或跨设备适配的案例",
            (RESEARCH, VALLEY,
             Citation(title="POI86 · 华为南京研究所2门参考点", url="https://www.poi86.com/poi/amap2/119633424.html"),
             Citation(title="POI86 · 云密城L栋参考点", url="https://www.poi86.com/poi/amap2/119723446.html")),
            1.7),  # 两个公开参考点之间的直线估算，不代表面试入口之间的距离。
    Profile(("中兴通讯南京研发中心", "中兴通讯南研中心", "中兴南研", "中兴通讯股份有限公司", "中兴通讯", "中兴", "ZTE"),
            "通信网络、集成电路与人工智能研发", AVENUE, "准备一次网络故障排查或高可用设计的复盘",
            (RESEARCH, VALLEY)),
    Profile(("润和软件", "江苏润和软件股份有限公司", "江苏润和软件", "润和", "HopeRun"),
            "金融软件与行业数字化", AVENUE, "准备一个业务系统上线、联调和回滚的案例",
            (VALLEY, Citation(title="润和软件 · 行业应用",
                              url="https://www.hoperun.com/news/newDetail/6a38aa0a35b21858de00ca15"))),
    Profile(("浩鲸科技", "浩鲸云计算科技股份有限公司", "浩鲸云计算", "浩鲸", "Whale Cloud"),
            "通信软件与行业数字化", "中国（南京）软件谷", "梳理一次从需求澄清到交付验收的经历",
            (Citation(title="南京市政府 · 浩鲸科技的通信软件与数字化业务",
                      url="https://www.nanjing.gov.cn/zzb/ywdt/bmdt_72661/202502/t20250206_5069419.html"),)),
    Profile(("亚信科技", "亚信科技(南京)有限公司", "亚信", "AsiaInfo"),
            "运营商软件、数据服务与系统集成", "南京有分支机构，具体园区待邀请方确认",
            "准备一个数据质量治理或多系统对接的案例",
            (Citation(title="亚信科技 · 分支机构及业务介绍",
                      url="https://www.asiainfo.com/zh_cn/content_3197.html"),)),
    Profile(("诚迈科技", "诚迈科技(南京)股份有限公司", "诚迈科技股份有限公司", "诚迈", "ArcherMind"),
            "操作系统与智能终端软件", AVENUE, "准备一次系统适配、兼容性测试或性能调优的复盘",
            (VALLEY, Citation(title="诚迈科技 · 公司介绍", url="https://www.archermind.com/about-us"))),
    Profile(("满帮集团", "江苏满运软件科技有限公司", "满帮", "运满满"),
            "数字货运与车货匹配", "中国（南京）软件谷", "准备一个供需匹配或订单异常处理的案例",
            (Citation(title="雨花台区政府 · 江苏满运与满帮集团",
                      url="https://www.njyh.gov.cn/ywdt/qnyw/202405/t20240531_4680021.html"),
             Citation(title="雨花台区政府 · 软件谷数字货运平台",
                      url="https://www.njyh.gov.cn/ywdt/gnzx/202410/t20241017_4788214.html"))),
    Profile(("中科创达", "南京中科创达软件科技有限公司", "中科创达软件股份有限公司", "ThunderSoft"),
            "智能操作系统与汽车软件", "南京市雨花台区三合路16号南京智能汽车产业园A座",
            "准备一次车载系统或嵌入式设备的调试复盘",
            (Citation(title="中科创达 · 南京办公地点", url="https://www.thundersoft.com/contact-us/"),
             Citation(title="中科创达 · 智能操作系统与汽车软件", url="https://www.thundersoft.com/company-overview/"))),
)

DIRECTORY = {alias.casefold(): profile for profile in PROFILES for alias in profile.aliases}
# 网易等仅作名称识别，不能据此推断在云密城设有办公室。
NAMES = sorted([*DIRECTORY, "网易", "网易游戏", "网易云音乐", "网易有道",
                "字节跳动", "腾讯", "阿里巴巴", "百度", "美团", "小米"], key=len, reverse=True)
KNOWN = re.compile("|".join(re.escape(name) for name in NAMES), re.I)
NAME = r"[A-Za-z0-9\u4e00-\u9fff·&()\-]{2,36}"
ROLES = ("大模型", "算法", "后端", "前端", "测试", "产品", "Java", "C++", "Python",
         "嵌入式", "运维", "数据分析", "研发", "开发", "笔试", "考试")
ROLE = re.compile("|".join(map(re.escape, ROLES)), re.I)


def detect_role(text: str) -> str | None:
    # 只接受原话中的岗位标签，不把模型生成的自由文本交给检索和长期记忆。
    found = {m[0].casefold() for m in ROLE.finditer(text)}
    return next((role for role in ROLES if role.casefold() in found), None)


PATTERNS = (
    re.compile(rf"(?:去|到|在|赴|参加)\s*({NAME}?)\s*(?:的)?(?:面试|笔试|面谈)"),
    re.compile(rf"(?:面试|应聘|面谈|目标公司|面试公司)\s*[:为是]?\s*({NAME})"),
)
NOT_COMPANY = re.compile(
    r"^(?:参会|参加|要|想|需|不|去|到|在|从|还|能|可|有|请|帮|结束|完|后|前|时|当天|当日|明天|今天|下周|"
    r"周[一二三四五六日]|上午|下午|晚上|应该|怎么|如何|什么|哪里|哪家|是否|住|订|打算|公司|一家|某家|某个)"
    r"|补贴|报销|政策|酒店|住宿|驿站|交通|接驳|地铁|机场|天隆寺|路线|攻略|经验|时间|注意|准备|材料|穿搭|"
    r"登记|岗位|工作|软件谷|云密城|园区|地点|手机|微信|电话|邮箱|隐私|求职|邀请|行程|问题|流程|建议|要求|"
    r"安排|面试|[点号路站岗楼栋座]|^\d"
    r"|^(?:南京市?|研发|技术|开发|后端|前端|产品|运营|测试|算法|工程师|职能|实习生?|应届生|HR|Java|"
    r"Python|企业|某公司|本地|外地)$",
    re.I,
)


def detect_company(text: str, hint: str | None = None) -> str | None:
    """模型只补原文中能定位的名称，避免把地名、职位和补贴问题发给企业服务。"""
    if explicit := re.search(rf"公司\s*[:为是]\s*({NAME})", text):
        text = "目标公司是" + explicit[1]
    for pattern in PATTERNS:
        for match in pattern.finditer(text):
            raw = re.sub(r"^(?:南京)?(?:软件谷|云密城)(?:云密城)?的?", "", match[1])
            if known := KNOWN.match(raw):
                return known[0]
            if city := CITY.match(raw):
                if not raw.endswith(("有限公司", "集团", "研究所", "研究院")):
                    raw = re.sub(r"^(?:的|去|到|在|参加|找)*", "", raw[city.end():])
                    if known := KNOWN.match(raw):
                        return known[0]
            raw = re.split(r"的|担任|应聘|面试|工程师|实习岗|怎么样|怎么走|需要|想问", raw)[0]
            if not raw.endswith(("公司", "集团", "研究所", "研究院")):
                raw = ROLE.split(raw, maxsplit=1)[0]
            if re.fullmatch(NAME, raw) and not NOT_COMPANY.search(raw) and not CITY.fullmatch(raw):
                return raw
    if match := KNOWN.search(text):
        return match[0]
    if (hint and hint in text and re.fullmatch(NAME, hint) and not NOT_COMPANY.search(hint)
            and not ROLE.fullmatch(hint) and not CITY.fullmatch(hint)):
        return hint
    return None
