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

    if (method === "POST" && pathname === "/api/v1/router/dispatch") {
      const payload = (req.postDataJSON() ?? {}) as { user_message?: string };
      const msg = payload.user_message ?? "";
      if (msg.includes("60天") || msg.includes("真的吗")) {
        return fulfillJson({
          decision_id: "dec-e2e-verify-60d",
          input_revision: 1,
          result_revision: 1,
          ruleset_version: "nj-20261219.1",
          headline: "经验核验发现 1 处高风险/冲突点（红灯）",
          direct_answer: "「宁青驿站可以随便连住60天」→ 须符合资格。一类单次最多5天、全年15天，二类单次最多10天、全年30天。",
          route: {
            primary_route: "EXPERIENCE",
            control_action: "NONE",
            response_mode: "claim_verdict",
            capabilities: { policy: "available", social_pulse: "available" },
            reasons: [],
          },
          evidence: {
            l1_rules: [
              {
                claim_id: "c001",
                quote: "宁青驿站可以随便连住60天",
                kind: "housing_policy",
                fact: "conflict",
                fit: "conditional",
                ad: "none",
                light: "red",
                reasons: ["ELIGIBILITY_REQUIRED", "SINGLE_LIMIT_EXCEEDED"],
                action: "须符合资格。一类单次最多5天，二类单次最多10天。",
                evidence: ["N"],
              },
            ],
            l2_field_pulse: [],
            l3_public_clues: [],
            ad_warnings: [],
          },
          policy_facts: [],
          suggested_actions: ["查看官方依据原文"],
          executed_nodes: ["stage0_partitioner", "stage1_classifier", "l1_claim_verify"],
          latency_ms: 4.2,
          plan: null,
          route_plan: null,
        });
      }
      if (msg.includes("别保存") || msg.includes("江宁")) {
        return fulfillJson({
          decision_id: msg.includes("别保存") ? "ephemeral:e2e001" : "dec-e2e-jn",
          input_revision: 1,
          result_revision: 1,
          ruleset_version: "nj-20261219.1",
          headline: "南京行动决策方案",
          direct_answer: msg.includes("别保存")
            ? "本次按你的要求仅作只读模拟，未写入个人行程、决策或偏好记忆。"
            : "你前往的是南京非云密城片区，不套用云密城专属接驳路线。",
          route: {
            primary_route: "GUIDE",
            control_action: "NONE",
            response_mode: "guide_plan",
            capabilities: { policy: "available", venue_ops: "unsupported" },
            reasons: msg.includes("别保存")
              ? ["USER_CONTROL_NO_SAVE"]
              : ["NANJING_NON_YUNMICHENG_DISTRICT"],
          },
          evidence: { l1_rules: [], l2_field_pulse: [], l3_public_clues: [], ad_warnings: [] },
          policy_facts: [],
          suggested_actions: [],
          executed_nodes: ["stage0_partitioner", "stage1_classifier", "guide_plan"],
          latency_ms: 4.0,
          plan: null,
          route_plan: null,
        });
      }
      return fulfillJson({
        decision_id: "dec-e2e-guide",
        input_revision: 1,
        result_revision: 1,
        ruleset_version: "nj-20261219.1",
        headline: msg.includes("上海") ? "上海行动决策方案" : "南京软件谷 · 云密城行动决策方案",
        direct_answer: "已识别为出行攻略需求，正在进入完整工作台。",
        route: {
          primary_route: "GUIDE",
          control_action: "NONE",
          response_mode: "guide_plan",
          capabilities: { policy: msg.includes("上海") ? "unsupported" : "available" },
          reasons: [],
        },
        evidence: { l1_rules: [], l2_field_pulse: [], l3_public_clues: [], ad_warnings: [] },
        policy_facts: [],
        suggested_actions: [],
        executed_nodes: ["stage0_partitioner", "stage1_classifier", "guide_plan"],
        latency_ms: 5.0,
        plan: null,
        route_plan: null,
      });
    }

    if (method === "GET" && pathname === "/api/v1/social/pulse") {
      return fulfillJson({
        venue_id: "yunmicheng",
        spot_id: "east_gate",
        obs_type: "gate_access",
        status: "reported",
        total_valid: 0,
        independent_sources: 0,
        leading_value: null,
        leading_count: 0,
        dissent_count: 0,
        breakdown: {},
        latest_observed_at: null,
        freshness_window_minutes: 2880,
        summary_text: "暂无近期现场实测。",
        disclaimer: "来自访客结构化实测，仅作近期现场参考，不替代官方公告。",
      });
    }

    if (method === "POST" && pathname === "/api/v1/social/share-cards") {
      return fulfillJson(
        {
          share_id: "share-e2e-001",
          question_type: "gate_access",
          venue_id: "yunmicheng",
          spot_id: "east_gate",
          time_window: "today",
          question_text: "你今天从南京软件谷 · 云密城东门进入了吗？目前通行情况如何？",
          answer_options: [
            { value: "walk_in", label: "可直接进入" },
            { value: "reservation_required", label: "需要提前预约 / 访客码" },
          ],
          status: "open",
          expires_at: "2027-01-01T00:00:00+00:00",
          pulse: {
            venue_id: "yunmicheng",
            spot_id: "east_gate",
            obs_type: "gate_access",
            status: "reported",
            total_valid: 0,
            independent_sources: 0,
            leading_value: null,
            leading_count: 0,
            dissent_count: 0,
            breakdown: {},
            latest_observed_at: null,
            freshness_window_minutes: 2880,
            summary_text: "暂无近期现场实测。",
            disclaimer: "来自访客结构化实测，仅作近期现场参考，不替代官方公告。",
          },
        },
        201
      );
    }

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
