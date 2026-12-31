"""只读规则、场景、演示与健康检查。"""

from fastapi import APIRouter, Query, Request

from app.engine.rules import rule
from app.errors import ServiceError
from app.repositories.catalog import CatalogLoadError
from app.repositories.scene import list_scenes
from app.schemas.api import DemoFixture, HealthResponse
from app.schemas.experience import SceneResponse
from app.schemas.policy import Catalog

router = APIRouter()


@router.get("/policies/nanjing")
async def policies(request: Request, version: str | None = Query(None, min_length=1, max_length=128)) -> Catalog:
    catalogs = request.app.state.catalogs
    if version is None:
        return catalogs.get_active_catalog()
    try:
        return catalogs.get_catalog(version)
    except CatalogLoadError:
        raise ServiceError("CATALOG_NOT_FOUND", "version") from None


@router.get("/venue/yunmicheng/scenes")
async def scenes(request: Request) -> SceneResponse:
    state = request.app.state
    return list_scenes(state.db, rule(state.catalogs.get_active_catalog(), "SOUTH"))


@router.get("/demo/fixture", response_model_exclude_unset=True)
async def demo_fixture(request: Request) -> DemoFixture:
    return request.app.state.demo


@router.get("/health")
async def health(request: Request) -> HealthResponse:
    state = request.app.state
    active = state.db.execute("SELECT version FROM catalog WHERE active = 1").fetchone()
    if not active or active["version"] != state.catalogs.get_active_catalog().version:
        raise ServiceError("CATALOG_UNAVAILABLE")
    mem = getattr(state, "memory", None)
    mem_backend = getattr(mem, "backend_name", "sqlite")
    return HealthResponse(
        ruleset_version=active["version"],
        providers=state.last_probes,
        memory_backend=mem_backend,
    )
