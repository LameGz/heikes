"""宁青驿站资格与共享年度额度初筛。"""

from dataclasses import dataclass

from app.schemas.base import Fit
from app.schemas.policy import Catalog, PoolData
from app.schemas.visit import VisitContext

from .rules import rule


def check_work_purpose(ctx: VisitContext, pool: PoolData) -> bool | None:
    work = ctx.eligibility.work
    if work is None:
        return None if ctx.purpose == "interview" else False
    return work in ("job_search", "onboarding")


def check_graduate(ctx: VisitContext, pool: PoolData) -> bool | None:
    e = ctx.eligibility
    if e.degree == "doctoral_student" and pool.doctoral_branch == "conditional_exempt_grad_years":
        return None
    if (e.degree == "below_college" or e.full_time is False
            or e.grad in ("not_yet", "over3") or e.age_band == "over35"):
        return False
    if (e.degree == "college_plus" and e.full_time is True
            and e.grad == "within3" and e.age_band == "under35"):
        return True
    return None


def check_housing(ctx: VisitContext, pool: PoolData) -> bool | None:
    e = ctx.eligibility
    housing = (e.family_owns, e.family_rents, e.family_dorm)
    if any(housing):
        return False
    return None if None in housing else True


def check_school_departure(ctx: VisitContext, pool: PoolData) -> bool | None:
    e = ctx.eligibility
    if e.local_school is False:
        return True
    return e.graduated_and_left if e.local_school is True else None


CONDITIONS = {
    "work": check_work_purpose,
    "graduate": check_graduate,
    "no_home": check_housing,
    "left": check_school_departure,
}


@dataclass(frozen=True)
class HousingResult:
    fit: Fit
    reasons: list[str]
    max_days_this_request: int | None = None
    used_units: int | None = None
    requested_units: int | None = None


def check_eligibility(ctx: VisitContext, catalog: Catalog) -> HousingResult:
    if not ctx.needs_lodging:
        return HousingResult("not_applicable", ["NO_LODGING_NEEDED"])
    nq = rule(catalog, "NQ")
    pool = nq.data
    e = ctx.eligibility
    checks = {key: CONDITIONS[key](ctx, pool) for key in nq.all_of}
    rejected = [f"{key.upper()}_NOT_MET" for key, value in checks.items() if value is False]
    if rejected:
        return HousingResult("not_applicable", rejected)

    missing = [code for value, code in (
        (ctx.check_in, "MISSING_CHECK_IN"), (ctx.days, "MISSING_STAY_DAYS"),
        (ctx.tier, "MISSING_TIER"),
    ) if value is None]
    if missing:
        return HousingResult("conditional", missing)
    if None in (e.quota_year, e.applications, e.used_a, e.used_b):
        return HousingResult("conditional", ["MISSING_QUOTA"])
    if e.quota_year != ctx.check_in.year:
        return HousingResult("conditional", ["QUOTA_YEAR_MISMATCH"])

    a, b = rule(catalog, "A").data, rule(catalog, "B").data
    tier, used_same = (a, e.used_a) if ctx.tier == "A" else (b, e.used_b)
    used = a.weight * e.used_a + b.weight * e.used_b
    requested = ctx.days * tier.weight
    if e.applications >= pool.max_apps:
        return HousingResult("not_applicable", ["APPLICATION_LIMIT_REACHED"], 0, used, requested)
    if used >= pool.max_units:
        return HousingResult("not_applicable", ["QUOTA_EXHAUSTED"], 0, used, requested)
    maximum = max(0, min(tier.single, tier.annual - used_same,
                         (pool.max_units - used) // tier.weight))
    if ctx.days > maximum:
        reason = "SINGLE_LIMIT_EXCEEDED" if ctx.days > tier.single else "QUOTA_EXCEEDED"
        return HousingResult("not_applicable", [reason], maximum, used, requested)
    pending = [
        "DOCTORAL_CONFIRMATION" if key == "graduate" and e.degree == "doctoral_student"
        else f"CHECK_{key.upper()}"
        for key, value in checks.items() if value is None
    ]
    if pending:
        return HousingResult("conditional", pending, maximum, used, requested)
    return HousingResult("applicable", ["ELIGIBILITY_MET"], maximum, used, requested)
