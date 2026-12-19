"""只在供应商请求的异步上下文内屏蔽 HTTPX 和 HTTP Core 请求日志。"""

import logging
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache

import httpx

_suppress = ContextVar("provider_request", default=False)


@lru_cache(maxsize=2)
def _ssl_context(trust_env: bool):
    # Windows 加载 CA 证书会同步阻塞其他并发请求。复用校验配置，代理和直连仍分开。
    return httpx.create_ssl_context(trust_env=trust_env)


def provider_client(timeout: int, *, trust_env: bool = True) -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=timeout, trust_env=trust_env, verify=_ssl_context(trust_env))


class _ProviderLogFilter(logging.Filter):
    def filter(self, record):
        return not _suppress.get()


for _name in ("httpx", "httpx2", "httpcore", "httpcore.connection", "httpcore.http11",
              "httpcore.http2", "httpcore.proxy", "httpcore.socks", "httpcore2", "httpcore2.connection",
              "httpcore2.http11", "httpcore2.http2", "httpcore2.proxy", "httpcore2.socks",
              "mcp.client.streamable_http", "mcp.client.sse", "mcp.client.client", "mcp.shared.dispatcher",
              "mcp.shared.jsonrpc_dispatcher"):
    logging.getLogger(_name).addFilter(_ProviderLogFilter())


@contextmanager
def private_request():
    token = _suppress.set(True)
    try:
        yield
    finally:
        _suppress.reset(token)
