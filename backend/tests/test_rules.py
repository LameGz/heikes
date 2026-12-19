from datetime import date, datetime

import pytest

from app.engine.calendar import check_shuttle
from app.engine.commute import check_commute
from app.engine.eligibility import (
    check_eligibility, check_graduate, check_housing,
    check_school_departure, check_work_purpose,
)
from app.engine.extract import extract_local
from app.engine.outfit import outfit
from app.engine.rules import rule
from app.engine.verify import derive_light, verify_claims
from app.providers.observations import RouteObservation, WeatherObservation
from app.schemas.visit import Eligibility, VisitContext


def context(**updates):
    values = dict(
        purpose='interview', arrival_at='2026-12-21T06:00:00+08:00',
        event_at='2026-12-21T10:00:00+08:00',
        boarding_at='2026-12-21T08:00:00+08:00', needs_lodging=True,
        check_in='2026-12-21', days=5, tier='A',
        eligibility=Eligibility(
            work='job_search', age_band='under35', degree='college_plus',
            full_time=True, grad='within3', local_school=False,
            family_owns=False, family_rents=False, family_dorm=False,
            quota_year=2026, applications=0, used_a=0, used_b=0,
        ),
    )
    values.update(updates)
    return VisitContext(**values)


def with_eligibility(ctx, **updates):
    return ctx.model_copy(update={'eligibility': ctx.eligibility.model_copy(update=updates)})


def verdict(text, ctx, catalog, kind=None):
    claims = extract_local(text)
    if kind:
        claims = [c for c in claims if c.kind == kind]
    assert claims, text
    return verify_claims(claims, ctx, catalog)[0]


@pytest.mark.parametrize('text,fact,reason', [
    pytest.param('宁青驿站一类单次住5天', 'verified', None, id='P01'),
    pytest.param('宁青驿站一类单次住15天', 'conflict', 'SINGLE_LIMIT_EXCEEDED', id='P02'),
    pytest.param('宁青驿站二类全年累计30天', 'verified', None, id='P03'),
    pytest.param('宁青驿站二类单次住30天', 'conflict', 'SINGLE_LIMIT_EXCEEDED', id='P04'),
    pytest.param('宁青驿站随便免费住30天', 'conflict', 'ELIGIBILITY_REQUIRED', id='P05'),
])
def test_housing_claims(catalog, text, fact, reason):
    v = verdict(text, context(), catalog, 'housing_policy')
    assert v.fact == fact
    if reason:
        assert reason in v.reasons and v.light == 'red'
    if fact == 'verified':
        assert (v.fit, v.light) == ('applicable', 'green')
    if '随便' in text:
        assert 'SINGLE_LIMIT_EXCEEDED' in v.reasons


@pytest.mark.parametrize('updates,elig,expected,reason', [
    pytest.param({'tier': 'B', 'days': 10}, {'used_a': 10, 'applications': 2}, 'applicable', 'ELIGIBILITY_MET', id='P06'),
    pytest.param({'days': 1}, {'applications': 3}, 'not_applicable', 'APPLICATION_LIMIT_REACHED', id='P07'),
    pytest.param({}, {'used_a': None}, 'conditional', 'MISSING_QUOTA', id='P08'),
    pytest.param({}, {'family_owns': True}, 'not_applicable', 'NO_HOME_NOT_MET', id='P09'),
    pytest.param({}, {'family_rents': True}, 'not_applicable', 'NO_HOME_NOT_MET', id='P10'),
    pytest.param({}, {'local_school': True, 'graduated_and_left': False}, 'not_applicable', 'LEFT_NOT_MET', id='P11'),
    pytest.param({'purpose': 'hackathon'}, {'work': 'none'}, 'not_applicable', 'WORK_NOT_MET', id='P12'),
    pytest.param({'purpose': 'conference'}, {'work': 'none'}, 'not_applicable', 'WORK_NOT_MET', id='P13'),
    pytest.param({}, {'degree': 'doctoral_student', 'grad': 'over3', 'age_band': 'over35'}, 'conditional', 'DOCTORAL_CONFIRMATION', id='P17'),
    pytest.param({}, {'used_a': 15, 'applications': 2}, 'not_applicable', 'QUOTA_EXHAUSTED', id='P18'),
    pytest.param({'check_in': None}, {}, 'conditional', 'MISSING_CHECK_IN', id='P19-check-in'),
    pytest.param({'days': None}, {}, 'conditional', 'MISSING_STAY_DAYS', id='P19-days'),
])
def test_eligibility_cases(catalog, updates, elig, expected, reason):
    ctx = with_eligibility(context(**updates), **elig)
    result = check_eligibility(ctx, catalog)
    assert result.fit == expected and reason in result.reasons
    v = verdict('宁青驿站一类单次住5天', ctx, catalog, 'housing_policy')
    assert v.fit == expected
    assert v.light == {'applicable': 'green', 'conditional': 'yellow', 'not_applicable': 'red'}[expected]
    if reason in ('APPLICATION_LIMIT_REACHED', 'QUOTA_EXHAUSTED'):
        assert result.max_days_this_request == 0
    if reason == 'ELIGIBILITY_MET':
        assert (result.used_units, result.requested_units) == (20, 10)


@pytest.mark.parametrize('text,fact,reason', [
    pytest.param('南京现在还能领1000元面试补贴', 'expired', 'POLICY_STOPPED', id='P14'),
    pytest.param('2024年当时有1000元面试补贴', 'verified', 'HISTORICAL_ONLY', id='P15'),
    pytest.param('某企业自行报销1000元面试交通费', 'needs_check', 'EMPLOYER_BENEFIT', id='P16'),
])
def test_subsidy(catalog, text, fact, reason):
    v = verdict(text, context(), catalog, 'subsidy_policy')
    assert v.fact == fact and reason in v.reasons
    if reason == 'POLICY_STOPPED':
        assert (v.fit, v.light) == ('not_applicable', 'red')
        assert {'OLD', 'E'} <= set(v.evidence)
    if reason == 'HISTORICAL_ONLY':
        assert v.fit == 'not_applicable'
    if reason == 'EMPLOYER_BENEFIT':
        assert 'POLICY_STOPPED' not in v.reasons


@pytest.mark.parametrize('at,fit,reasons', [
    pytest.param('2026-12-21T08:00:00+08:00', 'applicable', ['IN_WINDOW'], id='T01'),
    pytest.param('2026-12-20T08:00:00+08:00', 'not_applicable', ['NON_WORKDAY'], id='T02'),
    pytest.param('2026-12-20T12:00:00+08:00', 'not_applicable', ['NON_WORKDAY', 'OFF_PEAK'], id='T02b'),
    pytest.param('2026-12-21T12:00:00+08:00', 'not_applicable', ['OFF_PEAK'], id='T03'),
    pytest.param('2026-12-21T07:30:00+08:00', 'applicable', ['IN_WINDOW'], id='T04'),
    pytest.param('2026-12-21T09:30:00+08:00', 'not_applicable', ['OFF_PEAK'], id='T05'),
    pytest.param('2026-12-21T17:30:00+08:00', 'applicable', ['IN_WINDOW'], id='T06'),
    pytest.param('2026-12-21T19:30:00+08:00', 'not_applicable', ['OFF_PEAK'], id='T07'),
    pytest.param('2026-10-05T08:00:00+08:00', 'not_applicable', ['NON_WORKDAY'], id='T08'),
    pytest.param('2026-09-20T08:00:00+08:00', 'conditional', ['CHECK_CALENDAR'], id='T09'),
    pytest.param(None, 'conditional', ['MISSING_BOARDING'], id='T10'),
])
def test_shuttle_times(catalog, at, fit, reasons):
    instant = datetime.fromisoformat(at) if at else None
    result = check_shuttle(instant, catalog)
    assert result.fit == fit and result.reasons == reasons
    ctx = context(arrival_at='2026-01-01T00:00:00+08:00', event_at='2026-12-31T23:00:00+08:00', boarding_at=instant)
    claims = extract_local('天隆寺有免费接驳车')
    v = verify_claims(claims, ctx, catalog)[0]
    assert (v.fact, v.fit, v.light, v.reasons) == (
        'verified', fit, {'applicable': 'green', 'conditional': 'yellow', 'not_applicable': 'red'}[fit], reasons,
    )
    if reasons in (['NON_WORKDAY'], ['OFF_PEAK']):
        from app.engine.cards import build_cards
        cards = build_cards(ctx, catalog, claims, [v])
        codes = [card.code for card in cards.interview_day.travel]
        assert 'SHUTTLE_CANDIDATE' not in codes
        assert 'USE_REGULAR_TRANSIT' in codes


def test_T11(catalog):
    claims = extract_local('天隆寺天天有免费接驳')
    verdicts = verify_claims(claims, context(), catalog)
    by_predicate = {claim.predicate: v for claim, v in zip(claims, verdicts)}
    assert by_predicate['service'].fact == 'verified'
    assert by_predicate['frequency'].fact == 'conflict'


@pytest.mark.parametrize('hub', [pytest.param(None, id='T12'), pytest.param('南京南站', id='T13')])
def test_missing_origin(catalog, hub):
    claims = extract_local('地铁10分钟直达云密城')
    commute = [c for c in claims if c.kind == 'commute_estimate']
    assert commute
    for claim in commute:
        result = check_commute(claim)
        assert result.fact == 'insufficient_info' and result.estimate_minutes is None
        v = verify_claims([claim], context(arrival_hub=hub), catalog)[0]
        assert 'MISSING_ORIGIN' in v.reasons


@pytest.mark.parametrize('observation,fact,reason,minutes', [
    pytest.param(RouteObservation(status='ok', duration_seconds=1800), 'needs_check', 'CHECK_ROUTE', 30, id='T14'),
    pytest.param(RouteObservation(status='unavailable', reason='ROUTE_UNAVAILABLE'), 'needs_check', 'ROUTE_UNAVAILABLE', None, id='T15'),
    pytest.param(RouteObservation(status='unavailable', reason='AMBIGUOUS_PLACE'), 'needs_check', 'AMBIGUOUS_PLACE', None, id='T16'),
])
def test_route_observation(catalog, observation, fact, reason, minutes):
    claim = next(c for c in extract_local('从南京南站到云密城地铁10分钟') if c.kind == 'commute_estimate')
    assert claim.origin and claim.destination
    result = check_commute(claim, observation)
    assert (result.fact, result.reason, result.estimate_minutes) == (fact, reason, minutes)
    if minutes:
        assert result.basis == 'provider_estimate'


def test_T17(catalog):
    ctx = context(event_at='2026-12-21T08:00:00+08:00', boarding_at=None)
    v = verdict('天隆寺有免费接驳车', ctx, catalog, 'shuttle_transit')
    assert v.fit == 'conditional' and v.reasons == ['MISSING_BOARDING']

@pytest.mark.parametrize('checker,updates,expected', [
    (check_work_purpose, {'work': 'job_search'}, True),
    (check_work_purpose, {'work': 'none'}, False),
    (check_work_purpose, {'work': None}, None),
    (check_graduate, {'degree': 'college_plus'}, True),
    (check_graduate, {'degree': 'below_college'}, False),
    (check_graduate, {'age_band': 'at35'}, None),
    (check_graduate, {'degree': 'doctoral_student', 'age_band': 'over35', 'grad': 'over3'}, None),
    (check_housing, {'family_owns': False}, True),
    (check_housing, {'family_dorm': True}, False),
    (check_housing, {'family_rents': None}, None),
    (check_school_departure, {'local_school': False}, True),
    (check_school_departure, {'local_school': True, 'graduated_and_left': False}, False),
    (check_school_departure, {'local_school': True, 'graduated_and_left': None}, None),
])
def test_three_valued_conditions(catalog, checker, updates, expected):
    assert checker(with_eligibility(context(), **updates), rule(catalog, 'NQ').data) is expected


@pytest.mark.parametrize('index', range(5), ids=['zone-0', 'zone-1', 'zone-2', 'zone-3', 'zone-4'])
def test_five_temperature_bands(catalog, index):
    wear = rule(catalog, 'WEAR').data
    temp = wear.cuts[0] - 1 if index == 0 else wear.cuts[index - 1]
    items = outfit('interview', wear, WeatherObservation(status='ok', air_temperature=temp))
    assert any(wear.layers[index] in item for item in items)


def test_weather_fallbacks(catalog):
    wear = rule(catalog, 'WEAR').data
    items = outfit('interview', wear, WeatherObservation(status='ok', apparent_temperature=5, air_temperature=20, description='小雨'))
    assert any('体感约 5' in item for item in items)
    assert all(item in items for item in wear.rain_items)
    items = outfit('interview', wear, WeatherObservation(status='ok', air_temperature=20, description='小雨', precipitation_probability=0))
    assert any('气温约 20' in item for item in items)
    assert all(item not in items for item in wear.rain_items)
    items = outfit('interview', wear, WeatherObservation(status='ok', precipitation_probability=50))
    assert all(item in items for item in wear.rain_items)
    items = outfit('interview', wear, WeatherObservation(status='unavailable'))
    assert all(item in items for item in wear.base['interview'])
    assert any('暂无天气数据' in item for item in items)
    items = outfit('interview', wear, WeatherObservation(status='unavailable', reason='FORECAST_OUT_OF_RANGE'))
    assert all(item in items for item in wear.base['interview'])
    assert any('超出预报范围' in item for item in items)


def test_utc_crosses_shanghai_day(catalog):
    utc = datetime.fromisoformat('2026-12-20T00:00:00+00:00')
    assert check_shuttle(utc, catalog).reasons == ['NON_WORKDAY']
    utc = datetime.fromisoformat('2026-12-20T23:29:00+00:00')
    assert check_shuttle(utc, catalog).reasons == ['OFF_PEAK']


def test_2027_calendar(catalog):
    assert '2027' in catalog.calendars
    assert check_shuttle(datetime.fromisoformat('2027-01-01T08:00:00+08:00'), catalog).reasons == ['NON_WORKDAY']


@pytest.mark.parametrize('fact,fit,ad,expected', [
    ('verified', 'applicable', 'none', 'green'),
    ('verified', 'applicable', 'suspected_ad', 'yellow'),
    ('verified', 'applicable', 'off_platform_lead', 'red'),
    ('conflict', 'applicable', 'none', 'red'),
    ('expired', 'conditional', 'none', 'red'),
    ('needs_check', 'not_applicable', 'none', 'red'),
    ('insufficient_info', 'applicable', 'none', 'yellow'),
])
def test_light_priority(fact, fit, ad, expected):
    assert derive_light(fact, fit, ad) == expected
