from collections import defaultdict

from app.schemas.claim import Extraction, RawPostInput
from app.schemas.visit import VisitContext

EXPECTED_KINDS = {
    "housing_policy",
    "subsidy_policy",
    "shuttle_transit",
    "commute_estimate",
    "ad_lead",
    "subjective_tip",
}


def test_demo_context_is_valid_and_defaults_to_local(demo_data):
    fixture = demo_data["fixtures"][0]
    context = VisitContext.model_validate(fixture["context"])
    payload = RawPostInput.model_validate(
        {
            "context": fixture["context"],
            "raw_post_text": fixture["raw_post_text"],
            "source": fixture["source"],
            "allow_remote_extract": fixture["allow_remote_extract"],
        }
    )
    assert context.event_at.date().isoformat() == "2026-12-21"
    assert context.boarding_at is not None
    assert payload.source == "demo"
    assert payload.allow_remote_extract is False
    assert fixture["raw_post_text"].startswith("【演示样本】")


def test_nine_expected_claims_align_to_unicode_code_point_spans(demo_data):
    fixture = demo_data["fixtures"][0]
    extraction = Extraction.model_validate({"claims": fixture["expected_claims"]})
    assert len(extraction.claims) == 9
    assert {claim.kind for claim in extraction.claims} == EXPECTED_KINDS

    for claim in extraction.claims:
        assert 0 <= claim.start < claim.end <= len(fixture["raw_post_text"])
        assert fixture["raw_post_text"][claim.start : claim.end] == claim.quote


def test_two_shared_span_groups_cover_duration_direct_and_service_frequency(demo_data):
    fixture = demo_data["fixtures"][0]
    claims = Extraction.model_validate({"claims": fixture["expected_claims"]}).claims
    groups = defaultdict(list)
    for claim in claims:
        groups[(claim.start, claim.end, claim.quote)].append(claim)

    shared = [group for group in groups.values() if len(group) == 2]
    assert len(shared) == 2
    predicate_sets = [{claim.predicate for claim in group} for group in shared]
    assert {"duration", "direct"} in predicate_sets
    assert {"service", "frequency"} in predicate_sets

    duration = next(claim for claim in claims if claim.predicate == "duration")
    assert duration.origin is None
    assert duration.destination == "云密城"


def test_local_rules_cover_each_demo_sentence_and_predicate(demo_data, local_rules):
    fixture = demo_data["fixtures"][0]
    text = fixture["raw_post_text"]
    expected_by_quote = defaultdict(set)
    for claim in fixture["expected_claims"]:
        expected_by_quote[claim["quote"]].add(claim["predicate"])

    assert local_rules["index_contract"] == {
        "span_text": "equal_length_redacted_original",
        "index_unit": "unicode_code_points",
        "slice": "[start, end)",
        "nfkc_indexes_exported": False,
    }
    assert len(local_rules["rules"]) == 7
    for rule in local_rules["rules"]:
        assert text.count(rule["match"]) == 1
        assert set(rule["predicates"]) == expected_by_quote[rule["match"]]
        assert rule["shared_span"] is (len(rule["predicates"]) == 2)


def test_emoji_case_distinguishes_python_code_points_from_javascript_utf16(demo_data):
    case = demo_data["unicode_case"]
    text = case["text"]
    assert len(text) == case["python_code_point_length"] == 13
    assert len(text.encode("utf-16-le")) // 2 == case["javascript_utf16_length"] == 14
    assert text[case["start"] : case["end"]] == case["quote"]
    assert text[case["start"] : case["end"]] == "地铁10分钟直达云密城"