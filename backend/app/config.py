"""仅从后端根目录加载允许的服务配置，系统环境优先。"""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from app.db import BACKEND_ROOT
from app.repositories.catalog import DEFAULT_CATALOG_PATH

DATA_ROOT = BACKEND_ROOT / "data"
CORS_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]
PROVIDER_KEYS = {"LLM_API_BASE", "LLM_API_KEY", "LLM_MODEL", "AMAP_API_KEY",
                 "TINYFISH_API_BASE", "TINYFISH_API_KEY", "FUMIAN_ADMIN_TOKEN",
                 "XHS_MCP_URL", "NOWCODER_MCP_URL", "COMPANY_MCP_URL", "FUMIAN_OPEN_METEO"}


def load_env(path: Path = BACKEND_ROOT / ".env") -> None:
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        return
    for line in lines:
        key, sep, value = line.strip().removeprefix("export ").partition("=")
        key = key.strip()
        if not sep or key not in PROVIDER_KEYS or key in os.environ:
            continue
        value = value.strip()
        if value.startswith(("'", '"')):
            end = value.find(value[0], 1)
            if end == -1:
                continue
            value = value[1:end]
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0].rstrip()
        if "\0" not in value:
            os.environ.setdefault(key, value)


def _provider(key: str, default: str = "") -> str:
    return "" if os.getenv("FUMIAN_OFFLINE") == "1" else os.getenv(key, default)


if os.getenv("FUMIAN_OFFLINE") != "1":
    load_env()


@dataclass(frozen=True)
class Settings:
    database: str | Path = field(default_factory=lambda: os.getenv("FUMIAN_DB", str(DATA_ROOT / "fumian.db")))
    catalog_path: Path = DEFAULT_CATALOG_PATH
    rate_limit: int = field(default_factory=lambda: int(os.getenv("FUMIAN_RATE_LIMIT", "300")))
    ttl_seconds: int = 1800
    max_sessions: int = 1000
    llm_api_base: str = field(default_factory=lambda: _provider("LLM_API_BASE"), repr=False)
    llm_api_key: str = field(default_factory=lambda: _provider("LLM_API_KEY"), repr=False)
    llm_model: str = field(default_factory=lambda: _provider("LLM_MODEL"))
    amap_api_key: str = field(default_factory=lambda: _provider("AMAP_API_KEY"), repr=False)
    xhs_mcp_url: str = field(default_factory=lambda: _provider("XHS_MCP_URL"), repr=False)
    nowcoder_mcp_url: str = field(default_factory=lambda: _provider("NOWCODER_MCP_URL"), repr=False)
    open_meteo_enabled: bool = field(default_factory=lambda: _provider("FUMIAN_OPEN_METEO", "1") == "1")
    company_mcp_url: str = field(default_factory=lambda: _provider("COMPANY_MCP_URL"), repr=False)
    tinyfish_api_base: str = field(default_factory=lambda: _provider("TINYFISH_API_BASE"), repr=False)
    tinyfish_api_key: str = field(default_factory=lambda: _provider("TINYFISH_API_KEY"), repr=False)
    admin_api_token: str = field(default_factory=lambda: os.getenv("FUMIAN_ADMIN_TOKEN", ""), repr=False)
