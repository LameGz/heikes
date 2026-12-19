"""匿名 Cookie、请求频率限制和个性化响应缓存控制。"""

import re
import secrets
from collections import OrderedDict, deque
from time import monotonic

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import CORS_ORIGINS
from .errors import error_response


class RateLimiter:
    """按来源地址统计最近一分钟，换 Cookie 不重置配额。"""

    def __init__(self, limit: int):
        self.limit = limit
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()

    def allow(self, key: str) -> bool:
        now = monotonic()
        hits = self._hits.setdefault(key, deque())
        self._hits.move_to_end(key)
        if len(self._hits) > 4096:
            self._hits.popitem(last=False)
        while hits and hits[0] <= now - 60:
            hits.popleft()
        if len(hits) >= self.limit:
            return False
        hits.append(now)
        return True


def install_middleware(app: FastAPI, rate_limit: int) -> None:
    limiter = RateLimiter(rate_limit)

    @app.middleware("http")
    async def anonymous_session(request: Request, call_next):
        sid = request.cookies.get("fm_sid", "")
        new_session = not re.fullmatch(r"[0-9a-f]{64}", sid)
        if new_session:
            sid = secrets.token_hex(32)
        request.state.owner_session = sid
        if not limiter.allow(request.client.host if request.client else "local"):
            response = error_response("RATE_LIMITED")
        elif request.app.state.startup_error:
            response = error_response(request.app.state.startup_error)
        else:
            response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        if new_session:
            response.set_cookie("fm_sid", sid, path="/", httponly=True, samesite="lax",
                                secure=request.url.scheme == "https")
        return response

    # CORS 位于外层，错误响应同样支持带凭证跨域，预检不占用匿名配额。
    app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_credentials=True,
                       allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type"])
