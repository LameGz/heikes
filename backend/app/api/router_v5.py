"""MVP v5 路由调度、场点实况脉搏（Venue Pulse）与隐私隔离群聊求证卡 HTTP 接口。"""

import hmac

from fastapi import APIRouter, Query, Request

from app.errors import ServiceError
from app.repositories import mvp_store
from app.router.dispatcher import dispatch_request
from app.schemas.router import (
    DispatchRequest, DispatchResponse, FieldObservationInput, FieldObservationReceipt,
    FieldPulseSummary, ModerationActionInput, ModerationResult, ObservationType,
    PulseSpotId, PulseVenueId, ShareCardCreateInput, ShareCardPublicView, ShareCardRespondInput,
)

router = APIRouter()


def _is_admin(request: Request) -> bool:
    expected = getattr(request.app.state.settings, "admin_api_token", "") or ""
    if not expected:
        return False
    provided = request.headers.get("X-Admin-Token", "")
    return bool(provided) and hmac.compare_digest(provided, expected)


@router.post("/router/dispatch")
async def dispatch(body: DispatchRequest, request: Request) -> DispatchResponse:
    return await dispatch_request(request.app.state, request.state.owner_session, body)


@router.get("/router/decisions/{decision_id}")
async def read_decision(decision_id: str, request: Request) -> dict:
    item = mvp_store.get_decision(
        request.app.state.db, decision_id=decision_id, owner_session=request.state.owner_session
    )
    if item is None:
        raise ServiceError("DECISION_NOT_FOUND")
    return item


@router.get("/social/pulse")
async def get_pulse(
    request: Request,
    venue_id: PulseVenueId = Query("yunmicheng"),
    spot_id: PulseSpotId = Query("east_gate"),
    obs_type: ObservationType = Query("gate_access"),
) -> FieldPulseSummary:
    return mvp_store.aggregate_pulse(
        request.app.state.db, venue_id=venue_id, spot_id=spot_id, obs_type=obs_type
    )


@router.post("/social/observations", status_code=201)
async def submit_observation(body: FieldObservationInput, request: Request) -> FieldObservationReceipt:
    return mvp_store.record_observation(
        request.app.state.db, owner_session=request.state.owner_session, body=body
    )


@router.post("/social/share-cards", status_code=201)
async def create_share_card(body: ShareCardCreateInput, request: Request) -> ShareCardPublicView:
    return mvp_store.create_share_card(
        request.app.state.db, owner_session=request.state.owner_session, body=body
    )


@router.get("/social/share-cards/{share_id}")
async def read_share_card(share_id: str, request: Request) -> ShareCardPublicView:
    return mvp_store.get_share_card_public(request.app.state.db, share_id=share_id)


@router.post("/social/share-cards/{share_id}/respond", status_code=201)
async def respond_share_card(
    share_id: str, body: ShareCardRespondInput, request: Request
) -> FieldObservationReceipt:
    return mvp_store.respond_share_card(
        request.app.state.db,
        share_id=share_id,
        responder_session=request.state.owner_session,
        obs_value=body.obs_value,
        wait_bucket=body.wait_bucket,
        visitor_type=body.visitor_type,
    )


@router.post("/social/observations/{observation_id}/revoke")
async def revoke_observation(
    observation_id: str, body: ModerationActionInput, request: Request
) -> ModerationResult:
    return mvp_store.moderate_observation(
        request.app.state.db,
        observation_id=observation_id,
        action="revoke",
        actor=body.actor,
        reason=body.reason,
        requester_session=request.state.owner_session,
        is_admin=_is_admin(request),
    )


@router.post("/social/observations/{observation_id}/confirm")
async def confirm_observation(
    observation_id: str, body: ModerationActionInput, request: Request
) -> ModerationResult:
    expected = getattr(request.app.state.settings, "admin_api_token", "") or ""
    if not expected:
        raise ServiceError("ADMIN_DISABLED")
    if not _is_admin(request):
        raise ServiceError("FORBIDDEN")
    return mvp_store.moderate_observation(
        request.app.state.db,
        observation_id=observation_id,
        action="confirm",
        actor=body.actor,
        reason=body.reason,
        requester_session=request.state.owner_session,
        is_admin=True,
    )
