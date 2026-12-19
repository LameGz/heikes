import { readFileSync } from "node:fs";
import type { Page } from "@playwright/test";
import type {
  BudgetEstimateRequest,
  BudgetSummary,
  CatalogResponse,
  ExperienceListResponse,
  OrchestrateRequest,
  OrchestrateResponse,
  PreferenceMemoryListResponse,
  SceneResponse,
  TimelineSummaryResponse,
} from "../../src/types/api";

function loadFixture<T>(filename: string): T {
  const raw = readFileSync(new URL(`./${filename}`, import.meta.url), "utf-8");
  return JSON.parse(raw) as T;
}

export const fixtures = {
  orchestrateNanjing: loadFixture<OrchestrateResponse>("orchestrate-nanjing.json"),
  orchestrateShanghai: loadFixture<OrchestrateResponse>("orchestrate-shanghai.json"),
  budgetDefault: loadFixture<BudgetSummary>("budget-default.json"),
  budgetYouthStation: loadFixture<BudgetSummary>("budget-youth-station.json"),
  timelineSummary: loadFixture<TimelineSummaryResponse>("timeline-summary.json"),
  memories: loadFixture<PreferenceMemoryListResponse>("memories.json"),
  policiesNanjing: loadFixture<CatalogResponse>("policies-nanjing.json"),
  venueScenes: loadFixture<SceneResponse>("venue-scenes.json"),
  experiences: loadFixture<ExperienceListResponse>("experiences.json"),
};

/**
 * 拦截前端发出的所有 /api/v1/** 请求并返回离线 JSON 夹具，
 * 保证 E2E 不依赖后端服务、外部大模型或网络接口。
 */
export async function mockOfflineApi(page: Page): Promise<void> {
  await page.route("**/api/v1/**", async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    const pathname = url.pathname;
    const method = req.method().toUpperCase();

    const fulfillJson = (body: unknown, status = 200) =>
      route.fulfill({
        status,
        contentType: "application/json; charset=utf-8",
        body: JSON.stringify(body),
      });

    if (method === "POST" && pathname === "/api/v1/intent/orchestrate") {
      const payload = (req.postDataJSON() ?? {}) as Partial<OrchestrateRequest>;
      const msg = payload.user_message ?? "";
      if (msg.includes("上海")) {
        return fulfillJson(fixtures.orchestrateShanghai);
      }
      return fulfillJson(fixtures.orchestrateNanjing);
    }

    if (method === "POST" && pathname === "/api/v1/budget/estimate") {
      const payload = (req.postDataJSON() ?? {}) as Partial<BudgetEstimateRequest>;
      return fulfillJson(
        payload.use_youth_station
          ? fixtures.budgetYouthStation
          : fixtures.budgetDefault
      );
    }

    if (method === "GET" && pathname === "/api/v1/policies/nanjing") {
      return fulfillJson(fixtures.policiesNanjing);
    }

    if (method === "GET" && pathname === "/api/v1/memory/preferences") {
      return fulfillJson(fixtures.memories);
    }

    if (method === "GET" && pathname === "/api/v1/memory/timeline-summary") {
      return fulfillJson(fixtures.timelineSummary);
    }

    if (method === "GET" && pathname === "/api/v1/venue/yunmicheng/scenes") {
      return fulfillJson(fixtures.venueScenes);
    }

    if (method === "GET" && pathname === "/api/v1/experiences") {
      return fulfillJson(fixtures.experiences);
    }

    return fulfillJson(
      {
        error: {
          code: "UNMOCKED_API_ROUTE",
          message: `Unmocked API route in offline E2E: ${method} ${pathname}`,
        },
      },
      404
    );
  });
}
