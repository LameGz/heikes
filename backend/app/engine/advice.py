"""对话用的政策与园区提示。政策从计划的同一份规则快照读取。"""

from app.engine.calendar import check_shuttle
from app.engine.eligibility import check_eligibility
from app.engine.rules import rule
from app.engine.verify import describe
from app.schemas.intent import AdviceTier, Citation, HotelPolicyAdvice, LocalHighlights, ShuttleAdvice
from app.schemas.policy import Catalog
from app.schemas.visit import VisitContext

# 只作入职后的查询指引，不在原有资格规则中引入未经填写的参保信息。
AFTER_EMPLOYMENT = {
    "RENT": Citation(
        title="南京市人社局等部门 · 高校毕业生住房租赁补贴政策",
        url="https://rsj.nanjing.gov.cn/njsrlzyhshbzj/202603/P020260304508363189347.pdf",
    ),
    "LIVING": Citation(
        title="南京市政府 · 南京高校毕业生生活补贴开放预登记",
        url="https://www.nanjing.gov.cn/njxx/202606/t20260625_5865622.html",
    ),
}


def hotel_advice(ctx: VisitContext, catalog: Catalog) -> HotelPolicyAdvice:
    cash, pool = rule(catalog, "CASH"), rule(catalog, "NQ")
    a, b = rule(catalog, "A").data, rule(catalog, "B").data
    result = check_eligibility(ctx, catalog)
    condition = describe(result.reasons)
    if result.fit == "not_applicable":
        heading = "本次不适用宁青驿站"
    elif result.fit == "conditional":
        heading = "符合条件可优先申请宁青驿站"
    else:
        heading = "优先申请宁青驿站"
    summary = (f"按已核对的南京市级政策，自订商业酒店未见普惠报销，先按自费预算。"
               f"原 {cash.data.yuan} 元面试补贴已于 {cash.until} 停止。")

    def sources(ids: list[str]) -> list[Citation]:
        return [Citation(title=catalog.sources[k].title, url=str(catalog.sources[k].url))
                for k in ids if catalog.sources[k].url]

    return HotelPolicyAdvice(summary=summary, tiers=[
        AdviceTier(
            title=heading,
            detail=(f"初筛提示「{condition}」。来宁求职或入职青年需核对毕业年限、学历和在宁住所等条件。"
                    f"一类站单次最多 {a.single} 天，二类站单次最多 {b.single} 天。"
                    f"全年合计最多 {pool.data.max_apps} 次，一类住 1 天按二类 {a.weight} 天折算，"
                    f"共享 {pool.data.max_units} 天额度。免费过渡住宿需先申请，床位与审批以平台为准。"
                    f"入口为{pool.data.entry}。"),
            evidence=pool.sources, sources=sources(pool.sources),
        ),
        AdviceTier(
            title="自订酒店前先确认报销",
            detail=("宁青驿站提供指定站点住宿，自订房费不能拿发票兑换驿站待遇。"
                    "可比较天隆寺站与云密城周边可取消房型的房费和交通费。"
                    "订前向 HR 或主办方书面确认能否报销、限额、发票抬头与凭证要求。"),
            evidence=[*cash.sources, *pool.sources, "G"], sources=sources([*cash.sources, *pool.sources]),
        ),
        AdviceTier(
            title="入职参保后再查两项补贴",
            detail=("在宁就业并缴纳社保后，可按学历、毕业时间、参保记录及租住情况，分别核对高校毕业生"
                    "住房租赁补贴和生活补贴。两项均有独立条件，不能提前计入这次酒店预算。"),
            evidence=list(AFTER_EMPLOYMENT), sources=list(AFTER_EMPLOYMENT.values()),
        ),
    ])


def local_highlights(ctx: VisitContext, catalog: Catalog) -> LocalHighlights:
    check = check_shuttle(ctx.boarding_at, catalog)
    line = rule(catalog, "AI").data
    detail = describe(check.reasons)
    if check.fit == "applicable":
        detail += f"。可从{line.origin}乘免费接驳，到{line.alight}后步行至云密城。"
    else:
        detail += "。请先安排常规地铁、公交与步行换乘。"
    return LocalHighlights(
        reputation=("云密城是园区，面试体验要看具体公司和团队。"
                    "先问清楼栋、访客登记和面试轮次，个人面经只作参考。"),
        food=["赶时间可在云密城附近找明码标价的盖饭、面馆，提前避开午间排队。",
              "经天隆寺站可先比价快餐套餐，想吃南京小吃可搜鸭血粉丝汤或锅贴。"],
        lodging=[*rule(catalog, "AREA").data.items[:2]],
        shuttle=ShuttleAdvice(fit=check.fit, detail=detail, evidence=check.evidence),
        disclaimer="区域和餐饮为编辑建议，请现场核价，不含房源交易、余房保证或商家背书。",
    )
