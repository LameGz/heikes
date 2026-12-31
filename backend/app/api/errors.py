"""统一错误响应。只投影白名单键名，绝不使用请求正文、原值或异常文本。"""

import sqlite3

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.errors import ServiceError
from app.repositories.catalog import CatalogLoadError
from app.schemas.api import EnrichInput, ErrorDetail, ErrorResponse, PushInput, RecalculateInput
from app.schemas.claim import RawPostInput
from app.schemas.experience import ExperienceInput, RatingInput
from app.schemas.intent import OrchestrateInput
from app.schemas.router import (
    DispatchRequest, FieldObservationInput, ModerationActionInput,
    ShareCardCreateInput, ShareCardRespondInput,
)
from app.schemas.visit import Eligibility, VisitContext

ERRORS = {
    "INVALID_CONTEXT": (422, "请检查行程与请求字段。"),
    "INVALID_WEBHOOK_URL": (422, "请使用与所选渠道匹配的官方机器人 Webhook 地址。"),
    "INVALID_TIMELINE": (422, "请确认抵达时间不晚于乘车时间，乘车时间早于活动。"),
    "POST_TOO_LONG": (422, "帖子不能超过 4000 字。"),
    "INVALID_EXPERIENCE": (422, "请检查地点、日期、经验内容及授权勾选。"),
    "INVALID_OBSERVATION": (422, "请选择受支持的现场实测选项。"),
    "PII_DETECTED": (422, "包含无法安全处理的联系方式或引流内容，请删除后重试。"),
    "PLAN_NOT_FOUND": (404, "当前会话找不到该计划，请重新核验。"),
    "PLAN_EXPIRED": (410, "计划已过期，请重新核验。"),
    "DECISION_NOT_FOUND": (404, "当前会话找不到该决策记录。"),
    "SHARE_CARD_NOT_FOUND": (404, "找不到该求证卡或链接无效。"),
    "SHARE_CARD_EXPIRED": (410, "该求证卡已超过有效期或已关闭。"),
    "OBSERVATION_NOT_FOUND": (404, "找不到指定的现场实测记录。"),
    "FORBIDDEN": (403, "无权执行该操作。"),
    "ADMIN_DISABLED": (403, "服务端未启用管理员审核凭据，公开审核接口已关闭。"),
    "REVISION_CONFLICT": (409, "计划已更新，请同步最新行程与版本。"),
    "RATE_LIMITED": (429, "请求过于频繁，请稍后重试。"),
    "CATALOG_UNAVAILABLE": (503, "规则库暂不可用。"),
    "DATABASE_UNAVAILABLE": (503, "数据库暂不可用。"),
    "CATALOG_NOT_FOUND": (404, "找不到指定版本的规则库。"),
}

SAFE_FIELDS = {"venue", "limit", "offset", "version", "venue_id", "spot_id", "obs_type"}
for model in (RawPostInput, RecalculateInput, EnrichInput, ExperienceInput, VisitContext, Eligibility,
              OrchestrateInput, RatingInput, PushInput, DispatchRequest, FieldObservationInput,
              ShareCardCreateInput, ShareCardRespondInput, ModerationActionInput):
    SAFE_FIELDS.update(model.model_fields)


def error_response(code: str, fields=()) -> JSONResponse:
    status, message = ERRORS[code]
    error = ErrorDetail(code=code, message=message, fields=list(fields), retryable=status in (429, 503))
    return JSONResponse(ErrorResponse(error=error).model_dump(), status_code=status)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        code = "INVALID_EXPERIENCE" if "/experiences" in request.url.path else "INVALID_CONTEXT"
        fields = set()
        for error in exc.errors():
            location = error.get("loc", ())
            safe = [name for name in location if name in SAFE_FIELDS]
            if safe:
                fields.add(".".join(safe))
            if "webhook_url" in location:
                code = "INVALID_WEBHOOK_URL"
            elif error["type"] == "string_too_long" and {"raw_post_text", "custom_post_text", "quoted_post_text"}.intersection(location):
                code = "POST_TOO_LONG"
            elif str(error.get("ctx", {}).get("error", "")) == "INVALID_TIMELINE":
                code = "INVALID_TIMELINE"
        return error_response(code, sorted(fields))

    @app.exception_handler(ServiceError)
    async def domain_error(request: Request, exc: ServiceError):
        return error_response(exc.code, exc.fields)

    @app.exception_handler(sqlite3.Error)
    async def db_error(request: Request, exc: sqlite3.Error):
        return error_response("DATABASE_UNAVAILABLE")

    @app.exception_handler(CatalogLoadError)
    async def catalog_error(request: Request, exc: CatalogLoadError):
        return error_response("CATALOG_UNAVAILABLE")
