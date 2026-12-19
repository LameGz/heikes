"""意图编排 HTTP 入口。"""

from fastapi import APIRouter, Request

from app.engine.visit_graph import run_visit_graph
from app.schemas.intent import OrchestrateInput, OrchestrateResponse

router = APIRouter(prefix="/intent")


@router.post("/orchestrate")
async def orchestrate(body: OrchestrateInput, request: Request) -> OrchestrateResponse:
    return await run_visit_graph(request.app.state, request.state.owner_session, body)
