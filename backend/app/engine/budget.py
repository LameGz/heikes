"""按元估算一次往返和在宁食宿，金额不代表实时报价或政策审批。"""

from typing import get_args

from app.engine.transit_graph import AIRPORT, ALIASES, CITY, ORIGINS
from app.schemas.companion import BudgetCategory, BudgetEstimateRequest, BudgetItem, BudgetSummary

HOTEL_NIGHT = 240


def estimate_visit_budget(req: BudgetEstimateRequest) -> BudgetSummary:
    items: list[BudgetItem] = []
    totals = dict.fromkeys(get_args(BudgetCategory), 0)

    def add(item_id: str, category: BudgetCategory, title: str, price: int, quantity: int, note: str):
        amount = price * quantity
        items.append(BudgetItem(id=item_id, category=category, title=title, unit_price=price,
                                quantity=quantity, amount=amount, note=note))
        totals[category] += amount

    hub = (req.arrival_hub or "").strip()
    hub = ALIASES.get(hub, hub)
    if hub not in ORIGINS:
        hub = CITY
    if hub == AIRPORT:
        add("intercity", "intercity", "禄口机场往返机票", 680, 1, "往返合计，按实际航班票价调整。")
    elif hub in {"南京南站", "南京站"}:
        add("intercity", "intercity", f"{hub}往返高铁", 240, 1, "往返合计，按出发城市和席别调整。")
    else:
        add("intercity", "intercity", "市内出发", 0, 1, "按在宁出发估算，未计城际车票。")

    # 与路线卡共用单程参考票价；市内未知起点同样从天隆寺起算。
    _, _, metro_fare, _ = ORIGINS[hub]
    metro = "地铁 S1 转 1 号线往返" if hub == AIRPORT else "地铁 1 号线往返"
    add("metro", "local_transit", metro, metro_fare, 2,
        "从天隆寺起算，前段自填。" if hub == CITY else f"{hub}至天隆寺，按单程票价计两次。")
    if req.shuttle_active:
        add("last_mile", "local_transit", "最后一公里 · 免费接驳", 0, 1, "出发前请核对服务时段与班次。")
    else:
        add("last_mile", "local_transit", "最后一公里 · 备用公交或打车", 20, 1, "往返合计预留。")

    use_station = req.needs_lodging and req.use_youth_station and req.days > 0
    if req.needs_lodging and req.days:
        if use_station:
            add("lodging", "lodging", "宁青驿站", 0, req.days, "假设已获批并有床位，未获批请按酒店计费。")
        else:
            add("lodging", "lodging", "天隆寺或软件大道经济酒店", HOTEL_NIGHT, req.days, "自订房费按晚计，不预扣补贴。")

    add("meals", "meals", "园区公共食堂或周边简餐", 75, max(1, req.days), "每天三餐合计，至少按一天计。")
    printing = {"exam": "准考证", "conference": "参会资料", "hackathon": "参赛资料"}.get(req.purpose, "简历")
    add("contingency", "contingency", f"{printing}打印、备用打车及应急饮水", 35, 1, "全程预留一次。")
    return BudgetSummary(
        total=sum(totals.values()), use_youth_station=use_station,
        saving_with_youth_station=HOTEL_NIGHT * req.days if use_station else 0,
        by_category=totals, items=items, note="参考估算，可点击修改单价。金额单位为元，住宿按每个行程日一晚估算。",
    )
