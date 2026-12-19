from copy import deepcopy

import pytest
from pydantic import ValidationError

from app.schemas.cards import ActionCardBundle, PlanResponse
from app.schemas.claim import Extraction, ExtractedClaim, RawPostInput
from app.schemas.verdict import ProviderBundle, VerificationVerdict
from app.schemas.visit import VisitContext


def context_data(**overrides):
    data = {
        "purpose": "interview",
        "arrival_at": "2026-12-19T17:00:00+08:00",
        "event_at": "2026-12-21T10:00:00+08:00",
        "boarding_at": "2026-12-21T08:00:00+08:00",
        "arrival_hub": "南京南站",
        "needs_lodging": True,
        "check_in": "2026-12-20",
        "days": 2,
        "tier": "B",
    }
    data.update(overrides)
    return data


def claim_data(**overrides):
    data = {
        "start": 0,
        "end": 4,
        "quote": "测试断言",
        "subject": "测试",
        "kind": "subjective_tip",
        "predicate": "opinion",
        "polarity": "uncertain",
        "scope": "unspecified",
        "conditions": [],
    }
    data.update(overrides)
    return data


def test_context_accepts_null_optional_eligibility_and_missing_lodging_fields():
    context = VisitContext.model_validate(
        context_data(boarding_at=None, check_in=None, days=None, tier=None)
    )
    assert context.eligibility.work is None
    assert context.eligibility.used_a is None
    assert context.check_in is None
    assert context.days is None


def test_arrival_may_equal_event_only_when_boarding_is_absent():
    same_time = "2026-12-21T10:00:00+08:00"
    context = VisitContext.model_validate(
        context_data(arrival_at=same_time, event_at=same_time, boarding_at=None)
    )
    assert context.arrival_at == context.event_at

    with pytest.raises(ValidationError, match="INVALID_TIMELINE"):
        VisitContext.model_validate(
            context_data(arrival_at=same_time, event_at=same_time, boarding_at=same_time)
        )


@pytest.mark.parametrize(
    "overrides",
    [
        {"arrival_at": "2026-12-22T10:00:00+08:00", "boarding_at": None},
        {"boarding_at": "2026-12-19T16:00:00+08:00"},
        {"boarding_at": "2026-12-21T10:00:00+08:00"},
        {"arrival_at": "2026-12-19T17:00:00"},
        {"unexpected": "injected"},
        {"needs_lodging": 1},
        {"days": 0},
        {"eligibility": {"work": "unknown"}},
        {"eligibility": {"status": "verified"}},
    ],
)
def test_context_rejects_invalid_grammar_and_injected_fields(overrides):
    with pytest.raises(ValidationError):
        VisitContext.model_validate(context_data(**overrides))


def test_raw_post_defaults_to_local_and_enforces_4000_code_points():
    payload = RawPostInput.model_validate({"context": context_data()})
    assert payload.allow_remote_extract is False
    assert payload.raw_post_text is None

    RawPostInput.model_validate({"context": context_data(), "raw_post_text": "🚇" * 4000})
    with pytest.raises(ValidationError):
        RawPostInput.model_validate({"context": context_data(), "raw_post_text": "🚇" * 4001})


def test_claim_strictness_and_extraction_capacity():
    claim = ExtractedClaim.model_validate(claim_data(value=30))
    assert claim.value == 30
    assert claim.origin is None

    for invalid in (
        {"start": 0.0},
        {"end": 0},
        {"quote": ""},
        {"value": float("nan")},
        {"conditions": ["x"] * 9},
        {"fact": "verified"},
    ):
        with pytest.raises(ValidationError):
            ExtractedClaim.model_validate(claim_data(**invalid))

    Extraction.model_validate({"claims": [claim_data()] * 32})
    with pytest.raises(ValidationError):
        Extraction.model_validate({"claims": [claim_data()] * 33})


def test_verdict_requires_reason_and_rejects_invalid_provider_state():
    verdict = VerificationVerdict.model_validate(
        {
            "claim_id": "c001",
            "fact": "verified",
            "fit": "applicable",
            "ad": "none",
            "light": "green",
            "evidence": ["N"],
            "reasons": ["IN_WINDOW"],
            "action": "按现场班次乘车",
        }
    )
    assert verdict.light == "green"

    with pytest.raises(ValidationError):
        VerificationVerdict.model_validate(deepcopy(verdict.model_dump()) | {"reasons": []})
    with pytest.raises(ValidationError):
        ProviderBundle.model_validate({"llm": "success"})


def test_plan_response_contains_fixed_three_stage_four_dimension_cards():
    cards = ActionCardBundle()
    response = PlanResponse(
        plan_ref="plan-ref-1234567890",
        revision=1,
        ruleset_version="nj-20261219.1",
        cards=cards,
        coverage="none",
    )
    for stage in (cards.before_departure, cards.on_arrival, cards.interview_day):
        assert stage.stay == stage.travel == stage.wear == stage.avoid == []
    assert response.extraction_invocations == 0
    assert response.llm_reused is False