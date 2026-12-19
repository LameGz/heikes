"""OpenClaw / MCP stdio 只读入口。使用同一份发行规则，未导入 HTTP 应用与数据库生命周期。"""

import asyncio
import json
import re
import sys
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, model_validator

BACKEND = str(Path(__file__).resolve().parents[1] / "backend")
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)

from app.engine.extract import extract_local
from app.engine.verify import verify_claims
from app.privacy.redaction import mask_pii
from app.repositories.catalog import load_catalog
from app.schemas.base import Ad, Fact, Fit, Kind, Light, M, Txt
from app.schemas.visit import VisitContext

TOOL = "verify_visit_advice"
RESTRICTED_TEXT = re.compile(
    r"https?://|www\.|[a-z0-9-]+\.(?:com|net|cn|org|io|example)\b|"
    r"经度|纬度|坐标|longitude|latitude|路线明细|驾车路线|步行路线|途经|换乘站|"
    r"[-+]?\d{1,3}\.\d+\s*[,，]\s*[-+]?\d{1,3}\.\d+",
    re.I,
)


class ToolInput(M):
    context: VisitContext
    advice: str = Field(min_length=1, max_length=4000, strict=True)


class PublicEvidence(M):
    id: Txt
    title: Txt
    url: str
    checked_on: str


class Finding(M):
    claim_id: str = Field(pattern=r"^c\d{3}$")
    kind: Kind
    fact: Fact
    fit: Fit
    ad: Ad
    light: Light
    reason_codes: list[Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]*$")]] = Field(min_length=1)
    action: Txt
    evidence: list[PublicEvidence]


class ToolOutput(M):
    version: str
    coverage: Literal["complete", "partial", "none"]
    findings: list[Finding] = Field(max_length=32)

    @model_validator(mode="after")
    def official_only(self):
        catalog = load_catalog()
        if self.version != catalog.version:
            raise ValueError("INVALID_VERSION")
        for finding in self.findings:
            if RESTRICTED_TEXT.search(finding.action):
                raise ValueError("INVALID_OUTPUT")
            for evidence in finding.evidence:
                source = catalog.sources.get(evidence.id)
                if (not source or source.kind != "official" or not source.url
                        or evidence.url != str(source.url) or evidence.title != source.title
                        or evidence.checked_on != str(catalog.checked_on)):
                    raise ValueError("INVALID_EVIDENCE")
        return self


def verify_visit_advice(data: dict) -> ToolOutput:
    request = ToolInput.model_validate(data)
    catalog = load_catalog()
    claims = extract_local(mask_pii(request.advice))
    verdicts = verify_claims(claims, request.context, catalog)
    findings = []
    for claim, verdict in zip(claims, verdicts, strict=True):
        evidence = []
        for source_id in verdict.evidence:
            source = catalog.sources.get(source_id)
            if source and source.kind == "official" and source.url:
                evidence.append(PublicEvidence(
                    id=source_id, title=source.title, url=str(source.url),
                    checked_on=str(catalog.checked_on),
                ))
        findings.append(Finding(
            claim_id=verdict.claim_id, kind=claim.kind, fact=verdict.fact,
            fit=verdict.fit, ad=verdict.ad, light=verdict.light, reason_codes=verdict.reasons,
            action=verdict.action, evidence=evidence,
        ))
    return ToolOutput(version=catalog.version, coverage="partial" if findings else "none",
                      findings=findings)


async def main():
    from mcp.server import Server
    from mcp.server.stdio import stdio_server
    from mcp.types import CallToolResult, ListToolsResult, TextContent, Tool, ToolAnnotations

    async def list_tools(ctx, params):
        tool = Tool(
            name=TOOL, description="本地核验赴南京经验、政策与接驳适用性，不执行申请或查询地图。",
            inputSchema=ToolInput.model_json_schema(), outputSchema=ToolOutput.model_json_schema(),
            annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                                        idempotentHint=True, openWorldHint=False),
        )
        return ListToolsResult(tools=[tool])

    async def call_tool(ctx, params):
        try:
            if params.name != TOOL:
                raise ValueError("UNKNOWN_TOOL")
            output = verify_visit_advice(params.arguments or {}).model_dump(mode="json")
            return CallToolResult(
                content=[TextContent(type="text", text=json.dumps(output, ensure_ascii=False))],
                structuredContent=output,
            )
        except (ValueError, OSError, KeyError):
            # 不将校验错误、输入片段或本机文件路径交给客户端。
            return CallToolResult(isError=True, content=[
                TextContent(type="text", text="未核验。输入无效或本地规则不可用。")
            ])

    server = Server("fumian-nanjing", on_list_tools=list_tools, on_call_tool=call_tool)
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
