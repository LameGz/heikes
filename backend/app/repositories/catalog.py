"""规则库加载、8 项完整性校验与单事务激活。"""

import sqlite3
from pathlib import Path

from app.schemas.policy import (
    Catalog,
    GuideRule,
    HousingData,
    PolicyRule,
    PoolData,
    TransitRule,
    WearData,
)

BACKEND_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CATALOG_PATH = BACKEND_ROOT / "data" / "policies_nanjing.json"

# H2–H4 的确定性条件函数必须且只能注册这些名称；禁止 eval()。
SUPPORTED_CONDITIONS = frozenset(
    {
        "work",
        "graduate",
        "no_home",
        "left",
        "quota",
        "before_stop",
        "venue",
        "workday",
        "in_window",
        "south",
        "lodging",
        "occasion",
    }
)


class CatalogLoadError(ValueError):
    """聚合报告规则库导入错误，不携带任何用户输入。"""

    def __init__(self, issues: list[str]):
        self.issues = issues
        super().__init__("CATALOG_INVALID: " + "; ".join(issues))


def _clock_minutes(value: str) -> int:
    hour, minute = value.split(":")
    return int(hour) * 60 + int(minute)


def validate_catalog(catalog: Catalog) -> None:
    issues: list[str] = []
    seen_ids: set[str] = set()

    for source_id, source in catalog.sources.items():
        if source.kind == "official" and source.url is None:
            issues.append(f"OFFICIAL_SOURCE_WITHOUT_URL:{source_id}")

    for rule in catalog.rules:
        if rule.id in seen_ids:
            issues.append(f"DUPLICATE_RULE_ID:{rule.id}")
        seen_ids.add(rule.id)

        for source_id in rule.sources:
            if source_id not in catalog.sources:
                issues.append(f"UNKNOWN_SOURCE:{rule.id}:{source_id}")
            elif rule.status != "advice" and catalog.sources[source_id].kind != "official":
                issues.append(f"EDITORIAL_AS_OFFICIAL:{rule.id}:{source_id}")

        for condition in rule.all_of:
            if condition not in SUPPORTED_CONDITIONS:
                issues.append(f"UNKNOWN_CONDITION:{rule.id}:{condition}")

        if isinstance(rule, PolicyRule) and isinstance(rule.data, HousingData):
            pool = next(
                (
                    item.data
                    for item in catalog.rules
                    if isinstance(item, PolicyRule)
                    and item.id == rule.data.pool
                    and isinstance(item.data, PoolData)
                ),
                None,
            )
            if pool is None:
                issues.append(f"UNKNOWN_POOL:{rule.id}:{rule.data.pool}")

        if isinstance(rule, TransitRule):
            for start, end in rule.data.windows:
                if _clock_minutes(start) >= _clock_minutes(end):
                    issues.append(f"INVALID_TRANSIT_WINDOW:{rule.id}:{start}-{end}")

        if isinstance(rule, GuideRule) and isinstance(rule.data, WearData):
            wear = rule.data
            if any(left >= right for left, right in zip(wear.cuts, wear.cuts[1:])):
                issues.append(f"NON_INCREASING_WEAR_CUTS:{rule.id}")
            if len(wear.layers) != len(wear.cuts) + 1:
                issues.append(f"WEAR_LAYER_COUNT_MISMATCH:{rule.id}")
            if set(wear.base) != {"interview", "hackathon", "conference"}:
                issues.append(f"INCOMPLETE_PURPOSE_COVERAGE:{rule.id}")

    for year, calendar in catalog.calendars.items():
        if calendar.source not in catalog.sources:
            issues.append(f"UNKNOWN_CALENDAR_SOURCE:{year}:{calendar.source}")

    if issues:
        raise CatalogLoadError(issues)


def load_catalog(path: str | Path = DEFAULT_CATALOG_PATH) -> Catalog:
    catalog = Catalog.model_validate_json(Path(path).read_text(encoding="utf-8"))
    validate_catalog(catalog)
    return catalog


class CatalogRepository:
    """SQLite 持久化与进程内只读缓存；调用方可按版本 pin 会话规则。"""

    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection
        self._cache: dict[str, Catalog] = {}
        self._active_version: str | None = None

    def import_catalog(self, catalog: Catalog, *, activate: bool = True) -> None:
        validate_catalog(catalog)
        payload = catalog.model_dump_json()
        with self.connection:
            if activate:
                self.connection.execute("UPDATE catalog SET active = 0 WHERE active = 1")
            self.connection.execute(
                """
                INSERT INTO catalog(version, payload, active)
                VALUES (?, ?, ?)
                ON CONFLICT(version) DO UPDATE SET
                    payload = excluded.payload,
                    active = excluded.active
                """,
                (catalog.version, payload, int(activate)),
            )
        self._cache[catalog.version] = catalog
        if activate:
            self._active_version = catalog.version

    def get_catalog(self, version: str) -> Catalog:
        if version not in self._cache:
            row = self.connection.execute(
                "SELECT payload FROM catalog WHERE version = ?", (version,)
            ).fetchone()
            if row is None:
                raise CatalogLoadError([f"CATALOG_NOT_FOUND:{version}"])
            self._cache[version] = Catalog.model_validate_json(row["payload"])
        return self._cache[version]

    def get_active_catalog(self) -> Catalog:
        if self._active_version is not None:
            return self.get_catalog(self._active_version)
        row = self.connection.execute(
            "SELECT version FROM catalog WHERE active = 1"
        ).fetchone()
        if row is None:
            raise CatalogLoadError(["CATALOG_UNAVAILABLE"])
        self._active_version = row["version"]
        return self.get_catalog(self._active_version)