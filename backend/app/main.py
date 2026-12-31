"""运行方式：在 backend 下执行 python -m uvicorn app.main:app --workers 1。"""

import asyncio
import json
import sqlite3
from contextlib import asynccontextmanager, suppress

from fastapi import APIRouter, FastAPI
from pydantic import ValidationError

from app.api import companion, experiences, intent, plan, public, route, router_v5
from app.api.errors import install_error_handlers
from app.api.middleware import install_middleware
from app.config import DATA_ROOT, Settings
from app.db import connect, initialize_database
from app.engine.rules import rule
from app.mcp.company_intel import CompanyIntelProvider
from app.memory.mem0_adapter import create_memory_adapter
from app.providers.amap import AmapProvider
from app.providers.community import CommunityProvider
from app.providers.llm import LLMProvider
from app.providers.tinyfish import TinyFishSearchProvider
from app.providers.weather import WeatherProvider
from app.repositories.catalog import CatalogLoadError, CatalogRepository, load_catalog
from app.schemas.api import DemoFixture, ErrorResponse
from app.schemas.verdict import ProviderBundle
from app.sessions.plan_store import PlanStore


def _initialize(app: FastAPI) -> None:
    state = app.state
    settings = state.settings
    state.db = connect(settings.database)
    initialize_database(state.db)
    for table in ("published_experience", "experience", "experience_rating", "scene"):
        state.db.execute(f"SELECT 1 FROM {table} LIMIT 0")
    state.catalogs = CatalogRepository(state.db)
    catalog = load_catalog(settings.catalog_path)
    for name in ("NQ", "A", "B", "AI", "CASH", "SOUTH", "AREA", "GATE", "WEAR"):
        rule(catalog, name)
    state.catalogs.import_catalog(catalog)
    fixtures = json.loads((DATA_ROOT / "demo_posts.json").read_text(encoding="utf-8"))
    state.demo = DemoFixture.model_validate(fixtures["fixtures"][0])
    state.plans = PlanStore(settings.ttl_seconds, settings.max_sessions)
    state.memory = create_memory_adapter(settings, state.db)
    state.llm = LLMProvider(settings.llm_api_base, settings.llm_api_key, settings.llm_model)
    state.route = AmapProvider(settings.amap_api_key)
    state.weather = WeatherProvider(settings.amap_api_key, open_meteo_enabled=settings.open_meteo_enabled)
    state.community = CommunityProvider(settings.xhs_mcp_url, settings.nowcoder_mcp_url)
    state.company_intel = CompanyIntelProvider(settings.company_mcp_url)
    state.tinyfish = TinyFishSearchProvider(settings.tinyfish_api_base, settings.tinyfish_api_key)
    state.last_probes = ProviderBundle()


async def _expire(plans: PlanStore) -> None:
    while True:
        await asyncio.sleep(60)
        plans.purge()


@asynccontextmanager
async def lifespan(app: FastAPI):
    state = app.state
    state.startup_error = None
    state.db = None
    expiry_task = None
    try:
        try:
            _initialize(app)
            expiry_task = asyncio.create_task(_expire(state.plans))
        except sqlite3.Error:
            state.startup_error = "DATABASE_UNAVAILABLE"
        except (CatalogLoadError, OSError, ValidationError, json.JSONDecodeError):
            state.startup_error = "CATALOG_UNAVAILABLE"
        yield
    finally:
        if expiry_task is not None:
            expiry_task.cancel()
            with suppress(asyncio.CancelledError):
                await expiry_task
        mem = getattr(state, "memory", None)
        if mem is not None and hasattr(mem, "close"):
            with suppress(Exception):
                mem.close()
        if state.db is not None:
            state.db.close()


def create_app(settings: Settings | None = None) -> FastAPI:
    app = FastAPI(title="赴面 · 南京", version="4.2", lifespan=lifespan)
    app.state.settings = settings or Settings()
    install_error_handlers(app)
    install_middleware(app, app.state.settings.rate_limit)
    router = APIRouter(prefix="/api/v1", responses={422: {"model": ErrorResponse}})
    router.include_router(plan.router)
    router.include_router(intent.router)
    router.include_router(route.router)
    router.include_router(public.router)
    router.include_router(experiences.router)
    router.include_router(router_v5.router)
    app.include_router(router)
    app.include_router(companion.router)
    return app


app = create_app()
