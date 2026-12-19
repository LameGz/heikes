"""保留导航目的地和必要换乘点。距离与耗时用于行程预算，不表示实时导航。"""

from app.engine.rules import rule
from app.schemas.policy import Catalog
from app.schemas.route import RouteLeg, RoutePlan, Station

DESTINATION = "软件谷 · 云密城"
ADDRESS = "南京市雨花台区宁双路19号云密城"
AIRPORT = "禄口国际机场"
CITY = "市内出发"
ALIASES = {"南京南": "南京南站", "南京禄口国际机场": AIRPORT, "南京禄口机场": AIRPORT, "禄口机场": AIRPORT}
# 名称、示意坐标、距目的地的预算公里数。机场经南京南站换乘，地铁按全程一次计费。
SOUTH = ("nanjing_south", "南京南站", 31.9712, 118.7927, 6.8)
NORTH = ("nanjing", "南京站", 32.0868, 118.7970, 16.4)
LUKOU = ("lukou", AIRPORT, 31.7397, 118.8791, 41.5)
XINJIEKOU = ("xinjiekou", "新街口", 32.0410, 118.7840, 9.6)
TIANLONGSI = ("tianlongsi", "天隆寺", 31.9811, 118.7579, 1.2)
PARK = ("yunmicheng", DESTINATION, 31.9730, 118.7466, 0.0)
# 地铁上车点、至天隆寺预算时间、票价、行程覆盖半径
ORIGINS = {
    "南京南站": (SOUTH, 15, 3, 8.0),
    "南京站": (NORTH, 33, 4, 18.0),
    AIRPORT: (LUKOU, 60, 8, 45.0),
    "新街口": (XINJIEKOU, 20, 3, 12.0),
    CITY: (TIANLONGSI, 0, 0, 3.0),
}


def build_route_plan(arrival_hub: str | None, shuttle_active: bool, catalog: Catalog) -> RoutePlan:
    hub = (arrival_hub or "").strip()
    hub = ALIASES.get(hub, hub)
    if hub not in ORIGINS:
        hub = CITY
    origin, minutes, fare, radius = ORIGINS[hub]
    total = origin[-1]
    line = rule(catalog, "AI").data
    windows = "、".join(f"{start}–{end}" for start, end in line.windows)
    stations: list[Station] = []
    legs: list[RouteLeg] = []

    def add(point, kind, service, hint, note, *, mode="metro", duration=0, cost=0):
        uid, name, lat, lng, left = point
        if stations:
            previous = stations[-1]
            legs.append(RouteLeg(from_name=previous.name, to_name=name, mode=mode,
                                 distance_km=round(previous.km_to_dest - left, 1),
                                 duration_min=duration, fare_cny=cost))
        stations.append(Station(id=uid, name=name, kind=kind, line=service,
                                km_from_start=round(total - left, 1), km_to_dest=left,
                                lat=lat, lng=lng, exit_hint=hint, note=note))

    metro = "地铁1号线"
    if hub == AIRPORT:
        metro = "地铁S1号线 → 1号线"
        add(origin, "hub", "S1号线", "按航站楼地铁标识进站", "乘车至南京南站。")
        add(SOUTH, "transfer", "S1号线 → 1号线", "站内换乘", "转往八卦洲大桥南方向。",
            duration=minutes - ORIGINS["南京南站"][1], cost=fare)
        minutes, fare = ORIGINS["南京南站"][1], 0
    elif hub != CITY:
        direction = "八卦洲大桥南" if hub == "南京南站" else "中国药科大学"
        add(origin, "hub", "1号线", "按地铁标识进站", f"乘往{direction}方向，在天隆寺下车。")

    add(TIANLONGSI, "hub" if hub == CITY else "metro", "1号线",
        line.origin if shuttle_active else "出站后按地图步行至云密城",
        "市内路线仅从天隆寺起算。" if hub == CITY else "从这里开始计算最后一段行程。",
        duration=minutes, cost=fare)
    if shuttle_active:
        add(("yunmi_north", line.alight, 31.9747, 118.7480, 0.2), "shuttle_stop",
            "AI·镜界免费接驳", "下车后步行进园", "试运营班次以现场为准。",
            mode="shuttle", duration=9, cost=int(line.fare_cny))
    add(PARK, "destination", "步行", ADDRESS, "导航到园区后，按邀请函确认楼栋和访客入口。",
        mode="walk", duration=3 if shuttle_active else 16)
    return RoutePlan(
        origin_hub=hub, destination=DESTINATION, total_distance_km=total, service_radius_km=radius,
        estimated_minutes=sum(leg.duration_min for leg in legs),
        estimated_fare_cny=sum(leg.fare_cny for leg in legs), shuttle_active=shuttle_active,
        shuttle_status_label="可考虑免费接驳" if shuttle_active else "按常规交通安排",
        shuttle_window_hint=f"工作日 {windows}，以{line.origin}上车时间核对，试运营请复查班次。",
        metro_line=metro if hub != CITY else "天隆寺（1号线）起步", stations=stations, legs=legs,
    )
