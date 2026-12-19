"""只读路线重算，无计划会话及外部请求。"""

from fastapi import APIRouter, Request

from app.engine.calendar import check_shuttle
from app.engine.transit_graph import build_route_plan
from app.schemas.route import RoutePlan, RoutePlanInput

router = APIRouter(prefix="/route")


@router.post("/plan")
async def route_plan(body: RoutePlanInput, request: Request) -> RoutePlan:
    catalog = request.app.state.catalogs.get_active_catalog()
    shuttle = check_shuttle(body.boarding_at, catalog)
    return build_route_plan(body.arrival_hub, shuttle.fit == "applicable", catalog)
