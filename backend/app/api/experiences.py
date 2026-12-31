"""经验投稿始终进入待审队列。"""

import re

from fastapi import APIRouter, Query, Request

from app.engine.advertising import scan_lead
from app.errors import ServiceError
from app.memory.episodes import attach_feedback_to_episode
from app.privacy.redaction import FULLWIDTH, mask_pii, redact_experience
from app.repositories.experience import list_experiences, rate, submit
from app.schemas.base import Venue
from app.schemas.experience import ExperienceInput, ExperienceListResponse, ExperienceReceipt, RatingInput, RatingReceipt

router = APIRouter(prefix="/experiences")


def _safe_experience(text: str, field: str) -> tuple[str, bool]:
    try:
        safe, redacted = redact_experience(text)
    except ValueError:
        raise ServiceError("PII_DETECTED", field) from None
    view = re.sub(r"[\s\u200b-\u200f]", "", text.translate(FULLWIDTH))
    if scan_lead(text) != "none" or re.search(r"https?://|www\.|加(?:入)?[qQ]{2}|进群领|私信我", view, re.I):
        raise ServiceError("PII_DETECTED", field)
    return safe, redacted


@router.post("/rate", status_code=201)
async def rate_experience(body: RatingInput, request: Request) -> RatingReceipt:
    if not body.consent:
        raise ServiceError("INVALID_EXPERIENCE", "consent")
    target = body.target_id.strip()
    if not target or "\0" in target:
        raise ServiceError("INVALID_EXPERIENCE", "target_id")
    if mask_pii(target) != target or scan_lead(target) != "none" or "://" in target or "@" in target:
        raise ServiceError("PII_DETECTED", "target_id")
    text = (body.comment or "").strip()
    if "\0" in text:
        raise ServiceError("INVALID_EXPERIENCE", "comment")
    safe, redacted = _safe_experience(text, "comment") if text else (None, False)
    db, owner = request.app.state.db, request.state.owner_session
    attached = False
    with db:
        receipt = rate(db, owner_session=owner, venue=body.venue, target_type=body.target_type,
                       target_id=target, vote=body.vote, safe_comment=safe, pii_redacted=redacted)
        if safe and not redacted:
            attached = attach_feedback_to_episode(owner, body.episode_id, body.target_type, body.vote, safe, db=db)
    if attached:
        mem = getattr(request.app.state, "memory", None)
        if mem is not None and hasattr(mem, "mirror_episode_by_id"):
            mem.mirror_episode_by_id(owner, body.episode_id)
    return receipt


@router.post("/submit", status_code=201)
async def submit_experience(body: ExperienceInput, request: Request) -> ExperienceReceipt:
    text = body.text.strip()
    if not body.consent or len(text) < 5:
        raise ServiceError("INVALID_EXPERIENCE", "consent" if not body.consent else "text")
    safe, redacted = _safe_experience(text, "text")
    return submit(request.app.state.db, owner_session=request.state.owner_session, venue=body.venue,
                  observed_on=body.observed_on, safe_text=safe, pii_redacted=redacted)


@router.get("")
async def experiences(request: Request, venue: Venue | None = None,
                      limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)) -> ExperienceListResponse:
    return list_experiences(request.app.state.db, request.state.owner_session, venue, limit, offset)
