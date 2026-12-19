"""网络面经只提供可追溯的观察项。备考动作由本地规则生成，不能推断固定流程。"""

import re

from app.engine.web_clean import company_hit
from app.schemas.intent import Citation, CompanyIntel, Intent, RolePrepBrief, WebSearchResult

ROLE_METHODS = {
    "算法": "用一道算法题演练思路、复杂度和边界用例",
    "大模型": "用一项实验说明数据清洗、评测基线和推理成本",
    "后端": "画出请求链路，演练并发、超时和降级处理",
    "前端": "用一次页面优化说明渲染瓶颈和性能指标",
    "测试": "围绕一个关键流程设计边界、异常和回归用例",
    "产品": "用一个需求说明用户痛点、取舍和上线指标",
    "嵌入式": "复盘一次软硬件联调，说明时序和故障定位",
    "运维": "复盘一次告警，按监控、定位、恢复讲清过程",
    "数据分析": "从指标口径讲到数据验证和决策影响",
}
TOPICS = (
    (r"手撕|现场写代码|现场编程", "手撕算法", "限时手撕算法，边写边讲复杂度并跑边界用例"),
    (r"强化学习", "强化学习", "用一个强化学习案例讲清状态、动作、奖励和评估指标"),
    (r"控制算法", "控制算法", "对比两种控制算法的适用条件、稳定性和实测误差"),
    (r"项目深挖|深挖.{0,5}项目|简历.{0,16}项目|项目.{0,8}(?:追问|问答|复盘)", "简历项目深挖",
     "从简历选一个项目，讲清个人贡献、方案取舍和量化结果"),
    (r"大模型", "大模型", ROLE_METHODS["大模型"]),
    (r"自我介绍", "自我介绍", "准备一分钟自我介绍，把一项成果和岗位要求对应起来"),
)
ROUNDS = re.compile(r"一二面|[一二三四初终复]面(?!试官)|技术面|专业面|综合面|群面|HR面|(?<!每)[两一二三四1-4]轮(?:面试)?", re.I)
MINUTES = re.compile(r"(?<!\d)(\d{1,3})\s*(?:min(?:utes?)?|分钟)", re.I)
PANEL = re.compile(r"(?<![另第])([一二两三四1-4俩])\s*[位个名]?\s*面试官")
COUNTS = str.maketrans("二俩1234", "两两一两三四")


def _observations(text: str) -> tuple[list[str], list[str], bool]:
    # 避免把“没有手撕”等否定描述反向写成考查项。
    text = re.sub(r"(?:没(?:有|问|考)?|无需|不用|不考|不涉及)[^，。；、,！？]{0,16}|本来准备自我介绍", "", text)
    facts = [m[0] for m in ROUNDS.finditer(text)]
    for m in MINUTES.finditer(text):
        before = text[max(0, m.start() - 12):m.start()]
        if not re.search(r"步行|通勤|候场|提前|等待|地铁|车程|自我介绍", before):
            facts.append(f"约{m[1]}分钟")
    facts.extend(f"{m[1].translate(COUNTS)}位面试官" for m in PANEL.finditer(text))
    methods = []
    for pattern, label, method in TOPICS:
        if re.search(pattern, text):
            facts.append(label)
            methods.append(method)
    ssp = bool(re.search(r"(?<![A-Za-z])SSP(?![A-Za-z])", text, re.I))
    return list(dict.fromkeys(facts)), methods, ssp


def build_role_prep_brief(intent: Intent, company: CompanyIntel, web: list[WebSearchResult]) -> RolePrepBrief | None:
    if intent.purpose != "interview":
        return None
    formats, methods, sources = [], [], {}
    pitfalls = ["面经是个人经历，轮次、时长和考题以本次通知为准"]
    for item in web:
        if item.category != "company_role":
            continue
        text = f"{item.title} {item.snippet}"
        if intent.target_company and not company_hit(text, intent.target_company):
            continue
        facts, actions, ssp = _observations(text)
        if not facts and not ssp:
            continue
        if facts:
            formats.append("、".join(facts))
        if ssp:
            pitfalls.append("SSP 属于个案，先向招聘方核实定级和评估条件")
        methods.extend(actions)
        sources[item.url] = Citation(title=f"个人面经待核实 · {item.title}", url=item.url)
    # 多篇面经优先练习具体技术追问，其次才是通用的自我介绍。
    methods = [method for _, _, method in TOPICS if method in methods]
    if intent.target_role in ROLE_METHODS:
        methods.append(ROLE_METHODS[intent.target_role])
    methods.extend(company.interview_focus[:1])
    if not methods:
        methods.append("选一个项目讲清技术取舍和验证结果")
    label = " · ".join(filter(None, (intent.target_company, intent.target_role, "面试准备")))
    headline = f"{label}｜{len(sources)} 条相关面经供参考" if sources else f"{label}｜通用准备建议，未核实具体流程"
    return RolePrepBrief(headline=headline, interview_format=list(dict.fromkeys(formats)),
                         prep_methods=list(dict.fromkeys(methods)), pitfalls=list(dict.fromkeys(pitfalls)),
                         source_count=len(sources), sources=list(sources.values()))
