import json
from copy import deepcopy

import pytest

from app.repositories.catalog import (
    CatalogLoadError,
    CatalogRepository,
    load_catalog,
)
from app.schemas.policy import Catalog


def revalidate(payload):
    return Catalog.model_validate(payload)


def test_seed_loads_nine_rules_eight_sources_and_doctoral_branch(catalog):
    assert catalog.version == "nj-20261219.1"
    assert len(catalog.rules) == 9
    assert len(catalog.sources) == 8
    nq = next(rule for rule in catalog.rules if rule.id == "NQ")
    assert nq.data.doctoral_branch == "conditional_exempt_grad_years"
    assert set(catalog.calendars) == {"2026", "2027"}


def test_runtime_seed_is_identical_to_audited_spec(catalog):
    spec_path = (
        __import__("pathlib").Path(__file__).resolve().parents[3]
        / "docs"
        / "spec"
        / "policies_nanjing.seed.json"
    )
    spec_payload = json.loads(spec_path.read_text(encoding="utf-8"))
    assert catalog.model_dump(mode="json") == spec_payload


def test_duplicate_rule_id_rejected(catalog_payload):
    catalog_payload["rules"].append(deepcopy(catalog_payload["rules"][0]))
    with pytest.raises(CatalogLoadError, match="DUPLICATE_RULE_ID"):
        revalidate(catalog_payload) and None
        from app.repositories.catalog import validate_catalog

        validate_catalog(revalidate(catalog_payload))


def test_unknown_source_and_condition_rejected(catalog_payload):
    catalog_payload["rules"][0]["sources"] = ["NOT_EXISTS"]
    catalog_payload["rules"][0]["all_of"] = ["eval_payload"]
    from app.repositories.catalog import validate_catalog

    with pytest.raises(CatalogLoadError) as error:
        validate_catalog(revalidate(catalog_payload))
    assert "UNKNOWN_SOURCE" in str(error.value)
    assert "UNKNOWN_CONDITION" in str(error.value)


def test_official_source_requires_url(catalog_payload):
    catalog_payload["sources"]["N"]["url"] = None
    from app.repositories.catalog import validate_catalog

    with pytest.raises(CatalogLoadError, match="OFFICIAL_SOURCE_WITHOUT_URL"):
        validate_catalog(revalidate(catalog_payload))


def test_editorial_advice_cannot_back_documented_rule(catalog_payload):
    gate = next(rule for rule in catalog_payload["rules"] if rule["id"] == "GATE")
    gate["status"] = "documented"
    from app.repositories.catalog import validate_catalog

    with pytest.raises(CatalogLoadError, match="EDITORIAL_AS_OFFICIAL"):
        validate_catalog(revalidate(catalog_payload))


def test_housing_pool_must_exist(catalog_payload):
    housing = next(rule for rule in catalog_payload["rules"] if rule["id"] == "A")
    housing["data"]["pool"] = "MISSING_POOL"
    from app.repositories.catalog import validate_catalog

    with pytest.raises(CatalogLoadError, match="UNKNOWN_POOL"):
        validate_catalog(revalidate(catalog_payload))


def test_transit_window_must_be_start_before_end(catalog_payload):
    transit = next(rule for rule in catalog_payload["rules"] if rule["id"] == "AI")
    transit["data"]["windows"][0] = ["09:30", "07:30"]
    from app.repositories.catalog import validate_catalog

    with pytest.raises(CatalogLoadError, match="INVALID_TRANSIT_WINDOW"):
        validate_catalog(revalidate(catalog_payload))


@pytest.mark.parametrize("mutation", ["cuts", "layers", "purpose"])
def test_wear_integrity_rules(catalog_payload, mutation):
    wear = next(rule for rule in catalog_payload["rules"] if rule["id"] == "WEAR")
    if mutation == "cuts":
        wear["data"]["cuts"] = [5, 15, 15, 30]
    elif mutation == "layers":
        wear["data"]["layers"].pop()
    else:
        del wear["data"]["base"]["conference"]
    from app.repositories.catalog import validate_catalog

    expected = {
        "cuts": "NON_INCREASING_WEAR_CUTS",
        "layers": "WEAR_LAYER_COUNT_MISMATCH",
        "purpose": "INCOMPLETE_PURPOSE_COVERAGE",
    }[mutation]
    with pytest.raises(CatalogLoadError, match=expected):
        validate_catalog(revalidate(catalog_payload))


def test_missing_doctoral_branch_is_schema_error(catalog_payload):
    nq = next(rule for rule in catalog_payload["rules"] if rule["id"] == "NQ")
    del nq["data"]["doctoral_branch"]
    with pytest.raises(ValueError):
        revalidate(catalog_payload)


def test_single_active_catalog_and_version_pinned_read(connection, catalog):
    repository = CatalogRepository(connection)
    repository.import_catalog(catalog)
    newer = catalog.model_copy(deep=True, update={"version": "nj-test.2"})
    repository.import_catalog(newer)

    count = connection.execute("SELECT COUNT(*) FROM catalog WHERE active = 1").fetchone()[0]
    assert count == 1
    assert repository.get_active_catalog().version == "nj-test.2"
    assert repository.get_catalog("nj-20261219.1").version == "nj-20261219.1"

    with pytest.raises(CatalogLoadError, match="CATALOG_NOT_FOUND"):
        repository.get_catalog("missing-version")