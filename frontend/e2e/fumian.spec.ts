import { test, expect } from "@playwright/test";
import { fixtures, mockOfflineApi } from "./fixtures/mockApi";

test.describe("《赴面 · 南京》新版工作台离线 E2E 验收", () => {
  test.beforeEach(async ({ page }) => {
    await mockOfflineApi(page);
  });

  test("主流程：首页示例进入工作台 -> 总览 -> 地铁与路线 -> 花销预算 -> 经验与公司依据抽屉", async ({
    page,
  }) => {
    // 1. 首页点击示例提问进入结果页
    await page.goto("/");
    await expect(page.getByTestId("intent-input")).toBeVisible();
    await page.getByTestId("quick-prompt-interview_demo").click();

    // 2. 总览：核心结论、天气仪表盘、长记忆召回条、追问补全条
    await expect(page.getByTestId("hybrid-summary")).toBeVisible();
    await expect(page.getByTestId("hybrid-summary")).toContainText("云密城面试中兴算法岗");
    await expect(page.getByTestId("weather-dashboard")).toBeVisible();
    await expect(page.getByTestId("memory-recall-strip")).toBeVisible();
    await expect(page.getByTestId("memory-recall-strip")).toContainText(
      "中兴通讯南京研发中心"
    );
    await expect(page.getByTestId("clarification-strip")).toBeVisible();
    await expect(page.getByTestId("clarification-strip")).toContainText(
      "宁青驿站"
    );
    await expect(page.getByTestId("city-boundary-banner")).toHaveCount(0);

    // 3. 地铁与路线：面板可见且点击站点后切换站点详情
    await page.getByTestId("nav-map").click();
    const mapPanel = page.getByTestId("venue-map-panel");
    await expect(mapPanel).toBeVisible();

    await page.getByTestId("metro-station-yunmicheng").click();
    await expect(mapPanel).toContainText("距目的地还剩 0 km");
    await expect(mapPanel).toContainText("办理访客登记");

    await page.getByTestId("metro-station-nanjing_south").click();
    await expect(mapPanel).toContainText("距起点 0 km");
    await expect(mapPanel).toContainText("北广场站厅进地铁 1 号线");

    // 4. 花销预算：总额可见，切换宁青驿站后总额下降
    await page.getByTestId("nav-budget").click();
    const budgetTotalEl = page.getByTestId("budget-total");
    await expect(budgetTotalEl).toBeVisible();
    await expect(budgetTotalEl).toHaveText(String(fixtures.budgetDefault.total));

    const beforeTotal = Number((await budgetTotalEl.innerText()).trim());
    await page.getByTestId("toggle-youth-station").click();
    await expect(budgetTotalEl).toHaveText(
      String(fixtures.budgetYouthStation.total)
    );
    const afterTotal = Number((await budgetTotalEl.innerText()).trim());
    expect(afterTotal).toBeLessThan(beforeTotal);

    // 5. 经验与公司：企业档案、全网面经、政策断言卡片及官方依据抽屉
    await page.getByTestId("nav-verifier").click();
    await expect(page.getByTestId("company-intel-section")).toBeVisible();
    await expect(page.getByTestId("company-intel-section")).toContainText(
      "中兴通讯南京研发中心"
    );
    await expect(page.getByTestId("tinyfish-web-intel")).toBeVisible();
    await expect(page.getByTestId("claim-card-c001")).toBeVisible();
    await expect(page.getByTestId("claim-card-c002")).toBeVisible();

    // 打开宁青驿站断言依据抽屉
    await page.getByTestId("open-evidence-c001").click();
    await expect(page.getByTestId("evidence-drawer")).toBeVisible();
    await expect(page.getByTestId("drawer-housing-breakdown")).toBeVisible();
    await page.getByTestId("close-drawer").click();
    await expect(page.getByTestId("evidence-drawer")).toHaveCount(0);

    // 打开已停止补贴断言依据抽屉
    await page.getByTestId("open-evidence-c002").click();
    await expect(page.getByTestId("evidence-drawer")).toBeVisible();
    await expect(page.getByTestId("drawer-subsidy-timeline")).toBeVisible();
    await page.getByTestId("close-drawer").click();
    await expect(page.getByTestId("evidence-drawer")).toHaveCount(0);
  });

  test("外地城市边界：输入上海面试算法岗时显示城市边界提示且不误推南京路线", async ({
    page,
  }) => {
    await page.goto("/");
    await page.getByTestId("intent-input").fill("我明天去上海面试算法岗");
    await page.getByTestId("intent-submit").click();

    await expect(page.getByTestId("city-boundary-banner")).toBeVisible();
    await expect(page.getByTestId("city-boundary-banner")).toContainText("上海");
    await expect(page.getByTestId("hybrid-summary")).toBeVisible();
    await expect(page.getByTestId("memory-recall-strip")).toBeVisible();

    await page.getByTestId("nav-map").click();
    await expect(page.getByTestId("venue-map-panel")).toBeVisible();
    await expect(page.getByTestId("route-city-unsupported")).toBeVisible();
  });

  test("默认入口经过 v5 路由器：输入经验核验问题原地红灯核验，绝不触发旧编排伪造行程", async ({
    page,
  }) => {
    let legacyCalled = false;
    page.on("request", (req) => {
      if (req.url().includes("/api/v1/intent/orchestrate")) {
        legacyCalled = true;
      }
    });

    await page.goto("/");
    await page
      .getByTestId("intent-input")
      .fill("小红书说宁青驿站可以随便连住60天，是真的吗？");
    await page.getByTestId("intent-submit").click();

    await expect(page.getByTestId("v5-dispatch-card")).toBeVisible();
    await expect(page.getByTestId("v5-dispatch-card")).toContainText("EXPERIENCE");
    await expect(page.getByTestId("v5-dispatch-card")).toContainText("红灯");
    expect(legacyCalled).toBe(false);
  });

  test("冷启动零行程直达现场实况与群聊求证卡，且带别保存指令绝不触发旧编排", async ({
    page,
  }) => {
    let legacyCalled = false;
    page.on("request", (req) => {
      if (req.url().includes("/api/v1/intent/orchestrate")) {
        legacyCalled = true;
      }
    });

    await page.goto("/");
    await page
      .getByTestId("intent-input")
      .fill("周三去南京云密城面试，预算紧，帮我安排路线，别保存");
    await page.getByTestId("intent-submit").click();
    await expect(page.getByTestId("v5-dispatch-card")).toBeVisible();
    await expect(page.getByTestId("v5-dispatch-card")).toContainText("未写入");
    expect(legacyCalled).toBe(false);

    // 零行程冷启动点击“云密城现场”，直接进入实况脉搏与群聊求证卡
    await page.getByRole("button", { name: "云密城现场" }).click();
    await expect(page.getByTestId("venue-pulse-section")).toBeVisible();
    await page.getByTestId("create-share-card-btn").click();
    await expect(page.getByTestId("share-card-created")).toContainText("share-e2e-001");
  });
});
