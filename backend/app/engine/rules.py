"""从当前计划固定的规则快照读取参数。"""

from zoneinfo import ZoneInfo

from app.repositories.catalog import CatalogLoadError
from app.schemas.policy import Catalog, Rule

SHANGHAI = ZoneInfo("Asia/Shanghai")


def rule(catalog: Catalog, key: str) -> Rule:
    for item in catalog.rules:
        if item.id == key:
            return item
    raise CatalogLoadError([f"MISSING_RULE:{key}"])
