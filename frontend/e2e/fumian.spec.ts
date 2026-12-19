import { test, expect } from "@playwright/test";

test.describe("《赴面 · 南京》核心端到端验收", () => {
  test("UI01: 不粘贴帖子直接生成四维行动卡", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("verify-submit").click();
    await expect(page.getByTestId("stage-before_departure")).toBeVisible();
    await expect(page.getByTestId("stage-interview_day")).toBeVisible();
  });

  test("UI02-UI07: 载入演示样本、查看折算/补贴证据，以及周一→周日→平峰→早高峰零LLM即时重算", async ({
    page,
  }) => {
    let extractionRequests = 0;
    page.on("request", (req) => {
      if (req.url().includes("/api/v1/plan/verify-and-build")) {
        extractionRequests += 1;
      }
    });

    await page.goto("/");
    await page.getByTestId("load-demo").click();
    await page.getByTestId("verify-submit").click();

    // UI02: 鉴别室高亮与 ×2 共享 span 角标
    await expect(page.getByTestId("highlighted-post")).toBeVisible();
    await expect(page.getByTestId("claim-card-c001")).toBeVisible();

    // UI03: 宁青驿站 30 天抽屉含跨站折算明细
    await page.getByTestId("open-evidence-c003").click();
    await expect(page.getByTestId("drawer-housing-breakdown")).toBeVisible();
    await page.getByTestId("close-drawer").click();

    // UI04: 1000 元补贴抽屉含 2024 原政策与 2025 停止公告
    await page.getByTestId("open-evidence-c004").click();
    await expect(page.getByTestId("drawer-subsidy-timeline")).toBeVisible();
    await page.getByTestId("close-drawer").click();

    // 进入行动卡页面，周一 08:00 接驳应为候选
    await page.getByTestId("go-action-cards").click();
    await expect(page.getByTestId("shuttle-candidate")).toBeVisible();

    const beforeRecalc = extractionRequests;

    // UI05: 周一 08:00 -> 周日 08:00 即时重算
    await page.getByTestId("event-date").fill("2026-12-20");
    await page.getByTestId("boarding-time").fill("08:00");
    await page.getByTestId("recalculate").click();

    await expect(page.getByTestId("shuttle-candidate")).toHaveCount(0);
    await expect(page.getByTestId("regular-transit")).toBeVisible();
    await expect(page.getByTestId("shuttle-reason").first()).toContainText(
      /工作日|周末|节假日/
    );
    expect(extractionRequests).toBe(beforeRecalc);

    // UI06: 周一 12:00 平峰仍无接驳
    await page.getByTestId("event-date").fill("2026-12-21");
    await page.getByTestId("boarding-time").fill("12:00");
    await page.getByTestId("recalculate").click();
    await expect(page.getByTestId("shuttle-candidate")).toHaveCount(0);

    // UI07: 切回周一 08:00 接驳恢复
    await page.getByTestId("boarding-time").fill("08:00");
    await page.getByTestId("recalculate").click();
    await expect(page.getByTestId("shuttle-candidate")).toBeVisible();
    expect(extractionRequests).toBe(beforeRecalc);
  });

  test("UI12 & UI14: 提交现场经验进入待审且含敏感联系方式不回显", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("nav-venue").click();

    // 正常提交 -> 进入本人待审回执，不出现在公开列表
    await page.getByTestId("exp-text").fill("云密城东门入口清晰，首次到访建议提前十分钟找楼栋。");
    await page.getByTestId("exp-consent").check();
    await page.getByTestId("exp-submit").click();
    await expect(page.getByTestId("exp-success")).toBeVisible();
    await expect(page.getByTestId("my-submissions")).toBeVisible();

    // 含手机号纯引流 -> 拦截且页面绝不回显原手机号
    const phone = "13812345678";
    await page.getByTestId("exp-text").fill(`加我微信 ${phone} 直接安排内部房源`);
    await page.getByTestId("exp-consent").check();
    await page.getByTestId("exp-submit").click();
    await expect(page.getByTestId("exp-error")).toBeVisible();
    await expect(page.getByTestId("exp-error")).not.toContainText(phone);
  });
});
