import json
import os
from pathlib import Path

import httpx
import httpx2
import pytest
from fastapi.testclient import TestClient

os.environ["FUMIAN_OFFLINE"] = "1"  # 在导入应用之前隔离本机 .env 和供应商凭据。

from app.db import connect, initialize_database
from app.repositories.catalog import load_catalog

BACKEND_ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = BACKEND_ROOT / "data"


@pytest.fixture(autouse=True)
def no_external_http(monkeypatch):
    """保留 MockTransport 和本地回环测试，阻止意外访问真实服务。"""
    for transport in (httpx.AsyncHTTPTransport, httpx2.AsyncHTTPTransport):
        send = transport.handle_async_request

        async def local_only(self, request, original=send):
            if request.url.host not in {"127.0.0.1", "localhost", "::1"}:
                pytest.fail("离线测试禁止真实外网访问，请注入 MockTransport")
            return await original(self, request)

        monkeypatch.setattr(transport, "handle_async_request", local_only)


@pytest.fixture
def v2_client():
    from app.config import Settings
    from app.main import create_app

    with TestClient(create_app(Settings(database=":memory:")), base_url="http://testserver/api/v1/") as client:
        yield client


@pytest.fixture
def mock_http(monkeypatch):
    original = httpx.AsyncClient

    def install(handler):
        monkeypatch.setattr(httpx, "AsyncClient", lambda **opts: original(
            transport=httpx.MockTransport(handler), **opts))

    return install


@pytest.fixture
def connection():
    db = connect()
    initialize_database(db)
    yield db
    db.close()


@pytest.fixture
def catalog():
    return load_catalog(DATA_ROOT / "policies_nanjing.json")


@pytest.fixture
def catalog_payload(catalog):
    return catalog.model_dump(mode="json")


@pytest.fixture
def demo_data():
    return json.loads((DATA_ROOT / "demo_posts.json").read_text(encoding="utf-8"))


@pytest.fixture
def local_rules():
    return json.loads((DATA_ROOT / "local_extraction_rules.json").read_text(encoding="utf-8"))
