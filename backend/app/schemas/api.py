"""新增的请求与运维契约，复用原有计划响应。"""

from typing import Literal

from pydantic import Field, SecretStr, StrictBool, model_validator

from .base import M, Pos
from .cards import RefreshFeature
from .claim import ExtractedClaim, RawPostInput
from .verdict import ProviderBundle
from .visit import VisitContext

Channel = Literal["feishu", "wecom", "markdown_preview"]


class PushInput(M):
    plan_ref: str = Field(min_length=1, max_length=128)
    channel: Channel
    webhook_url: SecretStr | None = Field(None, max_length=2048)


class PushResponse(M):
    delivered: StrictBool
    channel: Channel
    message: str
    markdown_card: str
    ics_content: str


class RecalculateInput(M):
    plan_ref: str = Field(min_length=16, max_length=128)
    base_revision: Pos
    context: VisitContext


class EnrichInput(M):
    plan_ref: str = Field(min_length=16, max_length=128)
    revision: Pos
    context: VisitContext
    features: list[RefreshFeature] = Field(min_length=1, max_length=2)

    @model_validator(mode="after")
    def unique_features(self):
        if len(set(self.features)) != len(self.features):
            raise ValueError("DUPLICATE_FEATURE")
        return self


class HealthResponse(M):
    status: Literal["ok"] = "ok"
    api: Literal["ok"] = "ok"
    database: Literal["ok"] = "ok"
    ruleset_version: str
    providers: ProviderBundle
    memory_backend: str = "sqlite"


class ErrorDetail(M):
    code: str
    message: str
    fields: list[str]
    retryable: StrictBool


class ErrorResponse(M):
    error: ErrorDetail


class DemoFixture(RawPostInput):
    id: str
    marker: str
    # 演示 JSON 原样返回，避免给省略的可选字段填 null。
    expected_claims: list[ExtractedClaim]
