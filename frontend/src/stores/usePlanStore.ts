import { defineStore } from "pinia";
import { ref, computed } from "vue";
import { apiClient, ApiClientError } from "../api/client";
import type {
  ActionCardBundle,
  BudgetItem,
  BudgetSummary,
  CatalogResponse,
  ClarificationPrompt,
  CommunityPost,
  CompanyIntel,
  DispatchResponse,
  Eligibility,
  ExperienceListResponse,
  ExtractedClaim,
  FieldPulseSummary,
  HotelPolicyAdvice,
  KgSummary,
  LocalHighlights,
  ObservationType,
  OrchestrateResponse,
  ParsedIntent,
  PlanResponse,
  PreferenceMemoryItem,
  ProviderBundle,
  Purpose,
  RecalledMemory,
  RolePrepBrief,
  RouteModeHint,
  RoutePlan,
  RoutingStep,
  SceneResponse,
  ShareCardPublicView,
  TimelineSummaryResponse,
  VerificationVerdict,
  VisitContext,
  WeatherSnapshot,
  WebSearchResult,
} from "../types/api";
import { DEMO_POST_TEXT } from "../utils/labels";

export type NavTab = "intake" | "verifier" | "cards" | "venue";
export type WorkspaceSection =
  | "overview"
  | "route"
  | "budget"
  | "community"
  | "venue";

function createBlankEligibility(): Eligibility {
  return {
    work: null,
    first_visit: null,
    age_band: null,
    degree: null,
    full_time: null,
    grad: null,
    local_school: null,
    graduated_and_left: null,
    family_owns: null,
    family_rents: null,
    family_dorm: null,
    quota_year: null,
    applications: null,
    used_a: null,
    used_b: null,
  };
}

function createDemoEligibility(): Eligibility {
  return {
    work: "job_search",
    first_visit: true,
    age_band: "under35",
    degree: "college_plus",
    full_time: true,
    grad: "within3",
    local_school: false,
    graduated_and_left: null,
    family_owns: false,
    family_rents: false,
    family_dorm: false,
    quota_year: 2026,
    applications: 0,
    used_a: 0,
    used_b: 0,
  };
}

function toShanghaiIso(dateStr: string, timeStr: string): string {
  const safeTime = timeStr.length === 5 ? `${timeStr}:00` : timeStr;
  return `${dateStr}T${safeTime}+08:00`;
}

function extractDatePart(iso: string): string {
  return iso.slice(0, 10);
}

function extractTimePart(iso: string): string {
  return iso.slice(11, 16);
}

export const usePlanStore = defineStore("plan", () => {
  // 导航与弹窗状态
  const activeTab = ref<NavTab>("intake");
  const workspaceSection = ref<WorkspaceSection>("overview");
  const showLandingOverride = ref(false);
  const enteredWorkspace = ref(false);
  const activeDrawerClaimId = ref<string | null>(null);
  const activeDrawerCardId = ref<string | null>(null);
  const showPushModal = ref(false);
  const showMemoryDrawer = ref(false);

  // ===== v3.1 预算明细与用户偏好记忆状态 =====
  const budgetItems = ref<BudgetItem[]>([]);
  const removedBudgetItems = ref<BudgetItem[]>([]);
  const useYouthStation = ref(false);
  const budgetNote = ref("参考估算，点击任意金额可直接修改单价");
  const memories = ref<PreferenceMemoryItem[]>([]);
  const memoryMeta = ref({ decay_factor: 0.97, threshold: 2.0, top_k: 6 });
  const timelineSummary = ref<TimelineSummaryResponse | null>(null);
  const webIntel = ref<WebSearchResult[]>([]);
  const graphNodes = ref<string[]>([]);
  const rolePrepBrief = ref<RolePrepBrief | null>(null);
  const recalledMemories = ref<RecalledMemory[]>([]);
  const currentEpisodeId = ref<string | null>(null);
  const clarification = ref<ClarificationPrompt | null>(null);

  // ===== v2.0 AI 对话意图主入口状态 =====
  const userMessage = ref("");
  const useLiveLlm = ref(true);
  const autoFetchCommunity = ref(true);
  const orchestrating = ref(false);
  const parsedIntent = ref<ParsedIntent | null>(null);
  const routingTrace = ref<RoutingStep[]>([]);
  const weatherSnapshot = ref<WeatherSnapshot | null>(null);
  const hotelPolicyAdvice = ref<HotelPolicyAdvice | null>(null);
  const localHighlights = ref<LocalHighlights | null>(null);
  const communityPosts = ref<CommunityPost[]>([]);
  const hybridSummary = ref<string | null>(null);
  const kgSummary = ref<KgSummary | null>(null);
  const companyIntel = ref<CompanyIntel | null>(null);
  const routePlan = ref<RoutePlan | null>(null);

  // ===== 高级参数表单状态（折叠在微调抽屉 + 页面③快捷重算条） =====
  const currentCity = ref<string>("nanjing");
  const currentDestination = ref<"yunmicheng" | null>("yunmicheng");
  const purpose = ref<Purpose>("interview");
  const arrivalDate = ref("2026-12-19");
  const arrivalTime = ref("17:00");
  const eventDate = ref("2026-12-21");
  const eventTime = ref("10:00");
  const boardingTime = ref("08:00");
  const arrivalHub = ref("南京南站");
  const needsLodging = ref(true);
  const checkIn = ref("2026-12-20");
  const days = ref<number | null>(2);
  const tier = ref<"A" | "B" | null>("B");
  const eligibility = ref<Eligibility>(createBlankEligibility());

  // 原帖输入与后端展示状态物理分离（彻底杜绝后端 combined_post_text 回流导致 422 爆炸）
  const userDraftPostText = ref("");
  const rawPostText = ref("");
  const postSource = ref<"paste" | "demo">("paste");
  const allowRemoteExtract = ref(false);

  // MVP v5 路由、场点实况脉搏与求证卡状态
  const routeModeHint = ref<RouteModeHint>("auto");
  const v5DispatchResult = ref<DispatchResponse | null>(null);
  const venuePulse = ref<FieldPulseSummary | null>(null);
  const activeShareCard = ref<ShareCardPublicView | null>(null);

  // 后端返回核心计划状态
  const planRef = ref<string | null>(null);
  const revision = ref<number>(0);
  const rulesetVersion = ref<string>("nj-20261219.1");
  const claims = ref<ExtractedClaim[]>([]);
  const verdicts = ref<VerificationVerdict[]>([]);
  const cards = ref<ActionCardBundle | null>(null);
  const providers = ref<ProviderBundle>({
    llm: "not_requested",
    route: "not_requested",
    weather: "not_requested",
  });
  const coverage = ref<"complete" | "partial" | "none">("none");
  const planStatus = ref<"ok" | "partial">("ok");
  const lastExtractionInvocations = ref<number>(0);
  const lastLlmReused = ref<boolean>(false);
  const lastRecalcMs = ref<number | null>(null);

  // 政策库、实景与现场经验状态
  const catalog = ref<CatalogResponse | null>(null);
  const venueScenes = ref<SceneResponse | null>(null);
  const experienceList = ref<ExperienceListResponse>({
    items: [],
    my_submissions: [],
  });

  // 加载与错误恢复状态
  const submitting = ref(false);
  const slowWaitHint = ref(false);
  const recalculating = ref(false);
  const enriching = ref(false);
  const errorMessage = ref<string | null>(null);
  const sessionRecoveryNotice = ref<string | null>(null);
  const timelineClampNotice = ref<string | null>(null);

  let enrichController: AbortController | null = null;
  let recalcSeq = 0;
  let dispatchSeq = 0;
  let budgetSeq = 0;

  const hasPlan = computed(() => Boolean(planRef.value && cards.value));
  const isLandingMode = computed(
    () => (!hasPlan.value && !enteredWorkspace.value) || showLandingOverride.value
  );

  function goSection(sec: WorkspaceSection): void {
    enteredWorkspace.value = true;
    showLandingOverride.value = false;
    workspaceSection.value = sec;
    if (sec === "community") activeTab.value = "verifier";
    else if (sec === "venue") activeTab.value = "venue";
    else activeTab.value = "cards";
  }

  function backToLanding(): void {
    enteredWorkspace.value = false;
    showLandingOverride.value = true;
    currentEpisodeId.value = null;
    clarification.value = null;
    activeTab.value = "intake";
  }

  const claimPairs = computed(() => {
    return claims.value.map((claim, idx) => {
      const verdict = verdicts.value[idx];
      const claimId = verdict?.claim_id ?? `c${String(idx + 1).padStart(3, "0")}`;
      return { claimId, claim, verdict };
    });
  });

  const lightSummary = computed(() => {
    let green = 0;
    let yellow = 0;
    let red = 0;
    for (const v of verdicts.value) {
      if (v.light === "green") green += 1;
      else if (v.light === "yellow") yellow += 1;
      else red += 1;
    }
    return { total: verdicts.value.length, green, yellow, red };
  });

  function syncFormFromContext(ctx: VisitContext): void {
    const nextCity = ctx.city || "nanjing";
    if (nextCity !== currentCity.value || nextCity !== "nanjing") {
      useYouthStation.value = false;
    }
    currentCity.value = nextCity;
    currentDestination.value =
      currentCity.value === "nanjing" ? ctx.destination ?? "yunmicheng" : null;
    purpose.value = ctx.purpose;
    arrivalDate.value = extractDatePart(ctx.arrival_at);
    arrivalTime.value = extractTimePart(ctx.arrival_at);
    eventDate.value = extractDatePart(ctx.event_at);
    eventTime.value = extractTimePart(ctx.event_at);
    boardingTime.value = ctx.boarding_at ? extractTimePart(ctx.boarding_at) : "";
    arrivalHub.value = ctx.arrival_hub ?? (currentCity.value === "nanjing" ? "南京南站" : "");
    needsLodging.value = ctx.needs_lodging;
    checkIn.value = ctx.check_in ?? "";
    days.value = ctx.days;
    tier.value = ctx.tier;
    eligibility.value = { ...ctx.eligibility };
  }

  function buildVisitContext(): VisitContext {
    const isNanjing = currentCity.value === "nanjing";
    const arrivalAt = toShanghaiIso(arrivalDate.value, arrivalTime.value);
    const eventAt = toShanghaiIso(eventDate.value, eventTime.value);
    const boardingAt =
      isNanjing && boardingTime.value && boardingTime.value.trim().length > 0
        ? toShanghaiIso(eventDate.value, boardingTime.value.trim())
        : null;

    return {
      city: currentCity.value,
      purpose: purpose.value,
      arrival_at: arrivalAt,
      event_at: eventAt,
      boarding_at: boardingAt,
      destination: isNanjing ? currentDestination.value ?? "yunmicheng" : null,
      arrival_hub: isNanjing ? arrivalHub.value.trim() || null : null,
      needs_lodging: needsLodging.value,
      check_in: needsLodging.value && checkIn.value ? checkIn.value : null,
      days: needsLodging.value && days.value && days.value > 0 ? days.value : null,
      tier: needsLodging.value ? tier.value : null,
      eligibility: { ...eligibility.value },
    };
  }

  function enforceBoardingClamp(): void {
    timelineClampNotice.value = null;
    if (!boardingTime.value) return;
    const arrivalMs = Date.parse(toShanghaiIso(arrivalDate.value, arrivalTime.value));
    const eventMs = Date.parse(toShanghaiIso(eventDate.value, eventTime.value));
    const boardingMs = Date.parse(toShanghaiIso(eventDate.value, boardingTime.value));
    if (Number.isNaN(arrivalMs) || Number.isNaN(eventMs) || Number.isNaN(boardingMs)) {
      return;
    }
    if (boardingMs < arrivalMs || boardingMs >= eventMs) {
      boardingTime.value = "";
      timelineClampNotice.value =
        "活动日期与抵达时间接近，原乘车时间不在有效区间内，已自动清空计划乘车时间；如需核验接驳请重新选择。";
    }
  }

  function loadDemoFixture(): void {
    purpose.value = "interview";
    arrivalDate.value = "2026-12-19";
    arrivalTime.value = "17:00";
    eventDate.value = "2026-12-21";
    eventTime.value = "10:00";
    boardingTime.value = "08:00";
    arrivalHub.value = "南京南站";
    needsLodging.value = true;
    checkIn.value = "2026-12-20";
    days.value = 2;
    tier.value = "B";
    eligibility.value = createDemoEligibility();
    userDraftPostText.value = DEMO_POST_TEXT;
    rawPostText.value = DEMO_POST_TEXT;
    postSource.value = "demo";
    allowRemoteExtract.value = false;
    userMessage.value =
      "我周一上午10点去南京软件谷云密城面试研发岗，周六下午从南京南站到，计划周一8点坐接驳车，住2晚。帮我查查小红书经验靠谱吗，自己订酒店有没有补贴，周边吃什么实惠？";
    errorMessage.value = null;
    timelineClampNotice.value = null;
  }

  function applyPlanResponse(resp: PlanResponse): void {
    planRef.value = resp.plan_ref;
    revision.value = resp.revision;
    rulesetVersion.value = resp.ruleset_version;
    claims.value = resp.claims;
    verdicts.value = resp.verdicts;
    cards.value = resp.cards;
    providers.value = resp.providers;
    coverage.value = resp.coverage;
    planStatus.value = resp.status;
    lastExtractionInvocations.value = resp.extraction_invocations;
    lastLlmReused.value = resp.llm_reused;
    sessionRecoveryNotice.value = null;
  }

  function createLocalBudgetFallback(youthFree: boolean): BudgetSummary {
    const stayDays = Math.max(1, days.value ?? 2);
    const shuttleOk =
      routePlan.value?.shuttle_active ??
      Boolean(cards.value?.interview_day.travel.some((c) => c.code === "SHUTTLE_CANDIDATE"));
    const intercityPrice =
      arrivalHub.value === "禄口国际机场" ? 680 : arrivalHub.value === "市内出发" ? 0 : 240;
    const items: BudgetItem[] = [];
    if (intercityPrice > 0) {
      items.push({
        id: "intercity_roundtrip",
        category: "intercity",
        title: arrivalHub.value === "禄口国际机场" ? "往返机票参考" : "往返高铁参考",
        unit_price: intercityPrice,
        quantity: 1,
        amount: intercityPrice,
        note: `按 ${arrivalHub.value} 常见往返区间估算，可按实际车票改价`,
        removable: true,
      });
    }
    items.push({
      id: "metro_roundtrip",
      category: "local_transit",
      title: "市内地铁与接驳交通",
      unit_price: shuttleOk ? 4 : 24,
      quantity: 1,
      amount: shuttleOk ? 4 : 24,
      note: shuttleOk
        ? "地铁 1 号线往返 ¥4 + 软件谷免费接驳 ¥0"
        : "地铁往返 ¥4 + 非接驳时段备用打车/公交 ¥20",
      removable: true,
    });
    if (needsLodging.value) {
      items.push({
        id: "lodging_stay",
        category: "lodging",
        title: youthFree ? "宁青驿站免费住宿（需官方审核）" : "天隆寺 / 软件大道经济酒店",
        unit_price: youthFree ? 0 : 240,
        quantity: stayDays,
        amount: youthFree ? 0 : 240 * stayDays,
        note: youthFree
          ? "符合条件申领宁青驿站可享免费住宿，实际以官方审核为准"
          : "自订无市级住宿补贴，建议先问 HR / 主办方能否报销",
        removable: true,
      });
    }
    items.push(
      {
        id: "meals_daily",
        category: "meals",
        title: "园区食堂与周边简餐",
        unit_price: 75,
        quantity: stayDays,
        amount: 75 * stayDays,
        note: "云密城公共食堂 / 天隆寺商圈平价餐饮参考",
        removable: true,
      },
      {
        id: "contingency_kit",
        category: "contingency",
        title: "简历打印与应急备用",
        unit_price: 35,
        quantity: 1,
        amount: 35,
        note: "材料打印、饮水及临时打车预留",
        removable: true,
      }
    );
    const total = items.reduce((sum, it) => sum + it.amount, 0);
    return {
      total,
      use_youth_station: youthFree,
      saving_with_youth_station: needsLodging.value ? 240 * stayDays : 0,
      by_category: {},
      items,
      note: "参考估算，点击任意金额可直接修改单价",
    };
  }

  async function refreshBudget(youthFree = useYouthStation.value): Promise<void> {
    const mySeq = ++budgetSeq;
    if (currentCity.value !== "nanjing") {
      useYouthStation.value = false;
      budgetItems.value = [];
      removedBudgetItems.value = [];
      budgetNote.value = "非南京行程暂不套用南京地铁与宁青驿站预算模型，请按当地实际报价估算。";
      return;
    }
    useYouthStation.value = youthFree;
    const shuttleOk =
      routePlan.value?.shuttle_active ??
      Boolean(cards.value?.interview_day.travel.some((c) => c.code === "SHUTTLE_CANDIDATE"));
    try {
      const res = await apiClient.estimateBudget({
        arrival_hub: arrivalHub.value,
        days: Math.max(1, days.value ?? 2),
        needs_lodging: needsLodging.value,
        use_youth_station: youthFree,
        shuttle_active: shuttleOk,
        purpose: purpose.value,
      });
      // 防止慢返回的南京预算覆盖已切换的外地空预算或更新的请求
      if (mySeq !== budgetSeq || currentCity.value !== "nanjing") return;
      budgetItems.value = res.items;
      removedBudgetItems.value = [];
      budgetNote.value = res.note;
    } catch {
      if (mySeq !== budgetSeq || currentCity.value !== "nanjing") return;
      const fb = createLocalBudgetFallback(youthFree);
      budgetItems.value = fb.items;
      removedBudgetItems.value = [];
      budgetNote.value = fb.note;
    }
  }

  function updateBudgetItemUnitPrice(itemId: string, newPrice: number): void {
    const safePrice = Math.max(0, Math.round(newPrice));
    budgetItems.value = budgetItems.value.map((it) =>
      it.id === itemId
        ? { ...it, unit_price: safePrice, amount: safePrice * it.quantity }
        : it
    );
  }

  function removeBudgetItem(itemId: string): void {
    const found = budgetItems.value.find((it) => it.id === itemId);
    if (!found) return;
    budgetItems.value = budgetItems.value.filter((it) => it.id !== itemId);
    removedBudgetItems.value = [...removedBudgetItems.value, found];
  }

  function restoreBudgetItem(itemId: string): void {
    const found = removedBudgetItems.value.find((it) => it.id === itemId);
    if (!found) return;
    removedBudgetItems.value = removedBudgetItems.value.filter((it) => it.id !== itemId);
    budgetItems.value = [...budgetItems.value, found];
  }

  const budgetTotal = computed(() =>
    budgetItems.value.reduce((acc, it) => acc + it.amount, 0)
  );

  const budgetByCategory = computed(() => {
    const map: Record<string, number> = {
      intercity: 0,
      local_transit: 0,
      lodging: 0,
      meals: 0,
      contingency: 0,
    };
    for (const it of budgetItems.value) {
      map[it.category] = (map[it.category] ?? 0) + it.amount;
    }
    return map;
  });

  const potentialYouthSaving = computed(() => {
    if (!needsLodging.value) return 0;
    return 240 * Math.max(1, days.value ?? 2);
  });

  async function loadMemories(): Promise<void> {
    try {
      const res = await apiClient.listMemories();
      memories.value = res.items;
      memoryMeta.value = {
        decay_factor: res.decay_factor,
        threshold: res.threshold,
        top_k: res.top_k,
      };
    } catch {
      // 静默兜底
    }
  }

  async function loadTimelineSummary(months = 12): Promise<void> {
    try {
      timelineSummary.value = await apiClient.getTimelineSummary(months);
    } catch {
      // 后端 v4.0 未重启时静默兜底
    }
  }

  async function seedDemoLongTermEpisodes(): Promise<void> {
    const samples = [
      {
        event_date: "2026-05-16",
        city: "南京",
        purpose: "hackathon",
        target_company: "云密城",
        target_role: "AI应用开发",
        arrival_hub: "南京南站",
        estimated_budget: 460,
        reusable_lesson: "5月周末参加云密城比赛：周末无免费接驳车，住天隆寺3号口步行/打车最省时。",
      },
      {
        event_date: "2026-06-18",
        city: "南京",
        purpose: "interview",
        target_company: "中兴通讯南京研发中心",
        target_role: "算法",
        arrival_hub: "南京南站",
        estimated_budget: 520,
        reusable_lesson: "6月面中兴算法岗：一面双面试官深挖成绩与项目细节，宁青驿站需提前申请并预留15分钟办访客证。",
      },
      {
        event_date: "2026-09-10",
        city: "杭州",
        purpose: "interview",
        target_company: "杭州某AI科技公司",
        target_role: "算法",
        arrival_hub: "杭州东站",
        estimated_budget: 640,
        reusable_lesson: "跨城面试教训：纸质简历至少带3份，手撕算法题先讲思路再写边界条件。",
      },
    ];
    for (const ep of samples) {
      try {
        await apiClient.addMemoryEpisode(ep);
      } catch {
        // 忽略单条失败
      }
    }
    await addUserMemory("预算敏感，优先考虑宁青驿站与地铁1号线沿线", "lodging");
    await addUserMemory("面试前习惯提前15分钟到园区办理访客登记", "schedule");
    await loadTimelineSummary(12);
  }

  async function addUserMemory(content: string, category = "preference"): Promise<void> {
    const clean = content.trim();
    if (clean.length < 2) return;
    try {
      await apiClient.addMemory({ content: clean, category, weight: 7.0 });
      await loadMemories();
    } catch {
      // 忽略异常
    }
  }

  async function deleteUserMemory(memoryId: string): Promise<void> {
    try {
      await apiClient.deleteMemory(memoryId);
      memories.value = memories.value.filter((m) => m.memory_id !== memoryId);
    } catch {
      // 忽略异常
    }
  }

  async function clearAllMemories(): Promise<void> {
    try {
      await apiClient.clearMemories();
      memories.value = [];
    } catch {
      // 忽略异常
    }
  }

  function buildPlanContextSnapshot(): Record<string, unknown> {
    return {
      purpose: purpose.value,
      event_date: eventDate.value,
      event_time: eventTime.value,
      boarding_time: boardingTime.value,
      arrival_hub: arrivalHub.value,
      needs_lodging: needsLodging.value,
      days: days.value,
      hybrid_summary: hybridSummary.value,
      weather: weatherSnapshot.value
        ? {
            temp: weatherSnapshot.value.temperature_2m,
            apparent: weatherSnapshot.value.apparent_temperature,
            rain: weatherSnapshot.value.precipitation_probability,
            desc: weatherSnapshot.value.description,
          }
        : null,
      route_plan: routePlan.value,
      company_intel: companyIntel.value,
      hotel_policy_advice: hotelPolicyAdvice.value?.summary ?? null,
      budget: {
        total: budgetTotal.value,
        use_youth_station: useYouthStation.value,
        items: budgetItems.value.map((i) => ({
          title: i.title,
          amount: i.amount,
          note: i.note,
        })),
      },
      verdict_summary: lightSummary.value,
    };
  }

  function applyOrchestrateResponse(resp: OrchestrateResponse): void {
    parsedIntent.value = resp.intent;
    routingTrace.value = resp.routing_trace;
    weatherSnapshot.value = resp.weather_snapshot;
    hotelPolicyAdvice.value = resp.hotel_policy_advice;
    localHighlights.value = resp.local_highlights;
    communityPosts.value = resp.community_posts;
    hybridSummary.value = resp.hybrid_summary;
    kgSummary.value = resp.kg_summary ?? null;
    companyIntel.value = resp.company_intel ?? null;
    routePlan.value = resp.route_plan ?? null;
    webIntel.value = resp.web_intel ?? [];
    graphNodes.value = resp.graph_nodes ?? [];
    rolePrepBrief.value = resp.role_prep_brief ?? null;
    recalledMemories.value = resp.recalled_memories ?? [];
    currentEpisodeId.value = resp.episode_id ?? null;
    clarification.value = resp.clarification ?? null;
    if (resp.combined_post_text) {
      rawPostText.value = resp.combined_post_text;
    }
    syncFormFromContext(resp.intent.context);
    applyPlanResponse(resp.plan);
    showLandingOverride.value = false;
    workspaceSection.value = "overview";
    activeTab.value = "cards";
    lastRecalcMs.value = null;
    void refreshBudget(useYouthStation.value);
    void loadMemories();
    void loadTimelineSummary();
  }

  async function ensureCatalogLoaded(version?: string): Promise<void> {
    if (catalog.value && (!version || catalog.value.version === version)) return;
    try {
      catalog.value = await apiClient.getPolicies(version);
    } catch {
      // 政策库加载失败不阻断页面渲染
    }
  }

  /**
   * v2.0 核心入口：一句话自然语言 → 意图识别路由 + 5 路 MCP/引擎协同编排
   */
  async function submitIntentOrchestration(
    promptOverride?: string,
    useOverrideContext = false,
    continueEpisode = false
  ): Promise<boolean> {
    const text = (promptOverride ?? userMessage.value).trim();
    if (!text) {
      errorMessage.value = "请先输入一句话描述你的来宁计划，或点击上方场景胶囊快速开始。";
      return false;
    }
    userMessage.value = text;
    errorMessage.value = null;
    sessionRecoveryNotice.value = null;
    if (!continueEpisode) {
      currentEpisodeId.value = null;
    }
    orchestrating.value = true;
    submitting.value = true;
    slowWaitHint.value = false;

    const slowTimer = window.setTimeout(() => {
      if (orchestrating.value) slowWaitHint.value = true;
    }, 5000);

    try {
      const resp = await apiClient.orchestrateIntent({
        user_message: text,
        override_context: useOverrideContext ? buildVisitContext() : null,
        // 只发送用户主动粘贴的草稿原帖，绝不把上轮后端拼出来的 combined_post_text 回流提交！
        custom_post_text: userDraftPostText.value.trim()
          ? userDraftPostText.value.trim()
          : null,
        use_live_llm: useLiveLlm.value,
        auto_fetch_community: autoFetchCommunity.value,
        episode_id: continueEpisode ? currentEpisodeId.value : null,
      });
      applyOrchestrateResponse(resp);
      await ensureCatalogLoaded(resp.plan.ruleset_version);
      return true;
    } catch (e) {
      if (e instanceof ApiClientError) {
        errorMessage.value = e.message;
      } else {
        errorMessage.value = "意图路由编排失败，请确认后端 8000 服务已运行。";
      }
      return false;
    } finally {
      window.clearTimeout(slowTimer);
      orchestrating.value = false;
      submitting.value = false;
      slowWaitHint.value = false;
    }
  }

  /**
   * 保留原有结构化核验入口（兼容高级微调与 Playwright 验收流）
   */
  async function submitVerifyAndBuild(): Promise<boolean> {
    errorMessage.value = null;
    sessionRecoveryNotice.value = null;
    enforceBoardingClamp();

    const ctx = buildVisitContext();
    if (Date.parse(ctx.arrival_at) > Date.parse(ctx.event_at)) {
      errorMessage.value = "抵达南京时间不能晚于活动/面试开始时间，请检查日期。";
      return false;
    }

    submitting.value = true;
    slowWaitHint.value = false;
    const slowTimer = window.setTimeout(() => {
      if (submitting.value) slowWaitHint.value = true;
    }, 5000);

    try {
      const resp = await apiClient.verifyAndBuild({
        context: ctx,
        raw_post_text: rawPostText.value.trim() ? rawPostText.value : null,
        source: postSource.value,
        allow_remote_extract: allowRemoteExtract.value,
      });
      applyPlanResponse(resp);
      lastRecalcMs.value = null;
      await ensureCatalogLoaded(resp.ruleset_version);
      showLandingOverride.value = false;
      workspaceSection.value = resp.claims.length > 0 ? "community" : "overview";
      activeTab.value = resp.claims.length > 0 ? "verifier" : "cards";
      if (resp.refresh_required.length > 0) {
        void triggerEnrich(resp.plan_ref, resp.revision, ctx, resp.refresh_required);
      }
      return true;
    } catch (e) {
      if (e instanceof ApiClientError) {
        errorMessage.value = e.message;
      } else {
        errorMessage.value = "网络或后端服务暂不可用，请确认后端 8000 端口已启动。";
      }
      return false;
    } finally {
      window.clearTimeout(slowTimer);
      submitting.value = false;
      slowWaitHint.value = false;
    }
  }

  async function verifySingleCommunityPost(post: CommunityPost): Promise<void> {
    rawPostText.value = post.text;
    postSource.value = "paste";
    await submitVerifyAndBuild();
  }

  async function triggerRecalculate(): Promise<boolean> {
    if (!planRef.value) {
      return submitVerifyAndBuild();
    }
    errorMessage.value = null;
    enforceBoardingClamp();

    const ctx = buildVisitContext();
    if (Date.parse(ctx.arrival_at) > Date.parse(ctx.event_at)) {
      errorMessage.value = "活动日期不能早于抵达南京时间。";
      return false;
    }

    if (enrichController) {
      enrichController.abort();
      enrichController = null;
    }

    const mySeq = ++recalcSeq;
    recalculating.value = true;
    const started = performance.now();

    try {
      const resp = await apiClient.recalculate({
        plan_ref: planRef.value,
        base_revision: revision.value,
        context: ctx,
      });
      if (mySeq !== recalcSeq) return true;

      lastRecalcMs.value = Math.max(1, Math.round(performance.now() - started));
      applyPlanResponse(resp);
      // 仅南京云密城行程调用南京独立路线重算，外地城市绝不覆盖成云密城路线
      if (ctx.city === "nanjing" && ctx.destination === "yunmicheng") {
        try {
          routePlan.value = await apiClient.computeRoutePlan({
            arrival_hub: ctx.arrival_hub,
            event_at: ctx.event_at,
            boarding_at: ctx.boarding_at,
            destination: ctx.destination,
          });
        } catch {
          // 路线接口未就绪时由前端基于 cards 状态同步降级
        }
      }
      void refreshBudget(useYouthStation.value);
      if (resp.refresh_required.length > 0) {
        void triggerEnrich(resp.plan_ref, resp.revision, ctx, resp.refresh_required);
      }
      return true;
    } catch (e) {
      if (mySeq !== recalcSeq) return false;
      if (e instanceof ApiClientError) {
        if (e.status === 404 || e.status === 410) {
          sessionRecoveryNotice.value =
            "当前匿名会话已过期或服务已重启，请点击下方按钮一键重新核验生成赴面卡。";
        } else if (e.status === 409) {
          sessionRecoveryNotice.value =
            "检测到页面版本落后（409），请点击重新核验同步最新状态。";
        } else {
          errorMessage.value = e.message;
        }
      } else {
        errorMessage.value = "即时重算请求失败，请检查服务连接。";
      }
      return false;
    } finally {
      if (mySeq === recalcSeq) {
        recalculating.value = false;
      }
    }
  }

  async function triggerEnrich(
    targetPlanRef: string,
    targetRevision: number,
    ctx: VisitContext,
    features: ("route" | "weather")[]
  ): Promise<void> {
    if (enrichController) {
      enrichController.abort();
    }
    const controller = new AbortController();
    enrichController = controller;
    enriching.value = true;

    try {
      const resp = await apiClient.enrich(
        {
          plan_ref: targetPlanRef,
          revision: targetRevision,
          context: ctx,
          features,
        },
        controller.signal
      );

      if (
        controller.signal.aborted ||
        planRef.value !== targetPlanRef ||
        revision.value !== targetRevision
      ) {
        return;
      }

      if (resp && typeof resp === "object") {
        if ("claims" in resp && Array.isArray(resp.claims)) {
          claims.value = resp.claims as ExtractedClaim[];
        }
        if ("verdicts" in resp && Array.isArray(resp.verdicts)) {
          verdicts.value = resp.verdicts as VerificationVerdict[];
        }
        if ("cards" in resp && resp.cards) {
          cards.value = resp.cards as ActionCardBundle;
        }
        if ("providers" in resp && resp.providers) {
          providers.value = resp.providers as ProviderBundle;
        }
        if ("status" in resp && (resp.status === "ok" || resp.status === "partial")) {
          planStatus.value = resp.status;
        }
      }
    } catch {
      // 中止或降级时保持现有核心卡片稳定
    } finally {
      if (enrichController === controller) {
        enrichController = null;
        enriching.value = false;
      }
    }
  }

  async function loadVenueAndExperiences(): Promise<void> {
    try {
      const [scenesResp, expResp] = await Promise.all([
        apiClient.getVenueScenes(),
        apiClient.getExperiences("yunmicheng"),
      ]);
      venueScenes.value = scenesResp;
      experienceList.value = expResp;
    } catch {
      // 静默兜底
    }
  }

  async function dispatchV5Route(promptOverride?: string): Promise<DispatchResponse | null> {
    const text = (promptOverride ?? userMessage.value).trim();
    if (!text) {
      errorMessage.value = "请先输入一句话描述你的问题、帖子或出行计划。";
      return null;
    }
    userMessage.value = text;
    errorMessage.value = null;
    const mySeq = ++dispatchSeq;
    orchestrating.value = true;
    submitting.value = true;
    try {
      const sendQuote =
        routeModeHint.value !== "social" && userDraftPostText.value.trim().length > 0
          ? userDraftPostText.value.trim()
          : null;
      const resp = await apiClient.dispatchRoute({
        user_message: text,
        quoted_post_text: sendQuote,
        mode_hint: routeModeHint.value,
        decision_id: v5DispatchResult.value?.decision_id ?? null,
        use_live_llm: false,
        allow_external_search: false,
      });
      if (mySeq !== dispatchSeq) return null;
      v5DispatchResult.value = resp;
      return resp;
    } catch (e) {
      if (mySeq === dispatchSeq) {
        errorMessage.value =
          e instanceof ApiClientError ? e.message : "路由请求失败，请确认后端服务已运行。";
      }
      return null;
    } finally {
      if (mySeq === dispatchSeq) {
        orchestrating.value = false;
        submitting.value = false;
      }
    }
  }

  async function refreshShareCard(shareId: string): Promise<ShareCardPublicView | null> {
    try {
      const card = await apiClient.getShareCard(shareId);
      activeShareCard.value = card;
      venuePulse.value = card.pulse;
      return card;
    } catch {
      return null;
    }
  }

  async function loadVenuePulse(
    venueId = "yunmicheng",
    spotId = "east_gate",
    obsType: ObservationType = "gate_access"
  ): Promise<void> {
    try {
      venuePulse.value = await apiClient.getVenuePulse(venueId, spotId, obsType);
    } catch {
      // 后端未开启 v5 路由时静默兜底
    }
  }

  async function submitQuickPulse(
    spotId: string,
    obsType: ObservationType,
    obsValue: string
  ): Promise<boolean> {
    try {
      const receipt = await apiClient.submitFieldObservation({
        venue_id: "yunmicheng",
        spot_id: spotId,
        obs_type: obsType,
        obs_value: obsValue,
      });
      venuePulse.value = receipt.pulse;
      return true;
    } catch {
      return false;
    }
  }

  async function generateShareCard(
    questionType: "gate_access" | "shuttle_wait" | "queue" | "visitor_reg" | "canteen",
    spotId = "east_gate"
  ): Promise<ShareCardPublicView | null> {
    try {
      const card = await apiClient.createShareCard({
        decision_id: v5DispatchResult.value?.decision_id ?? null,
        question_type: questionType,
        venue_id: "yunmicheng",
        spot_id: spotId,
        time_window: "today",
      });
      activeShareCard.value = card;
      venuePulse.value = card.pulse;
      return card;
    } catch {
      return null;
    }
  }

  function openEvidenceByClaim(claimId: string): void {
    activeDrawerCardId.value = null;
    activeDrawerClaimId.value = claimId;
  }

  function openEvidenceByCard(cardId: string, firstClaimId?: string): void {
    activeDrawerClaimId.value = firstClaimId ?? null;
    activeDrawerCardId.value = cardId;
  }

  function closeEvidenceDrawer(): void {
    activeDrawerClaimId.value = null;
    activeDrawerCardId.value = null;
  }

  return {
    activeTab,
    workspaceSection,
    showLandingOverride,
    isLandingMode,
    goSection,
    backToLanding,
    activeDrawerClaimId,
    activeDrawerCardId,
    showPushModal,
    showMemoryDrawer,
    budgetItems,
    removedBudgetItems,
    useYouthStation,
    budgetNote,
    budgetTotal,
    budgetByCategory,
    potentialYouthSaving,
    memories,
    memoryMeta,
    timelineSummary,
    webIntel,
    graphNodes,
    rolePrepBrief,
    recalledMemories,
    currentEpisodeId,
    clarification,
    refreshBudget,
    updateBudgetItemUnitPrice,
    removeBudgetItem,
    restoreBudgetItem,
    loadMemories,
    loadTimelineSummary,
    seedDemoLongTermEpisodes,
    addUserMemory,
    deleteUserMemory,
    clearAllMemories,
    buildPlanContextSnapshot,
    userMessage,
    useLiveLlm,
    autoFetchCommunity,
    orchestrating,
    parsedIntent,
    routingTrace,
    weatherSnapshot,
    hotelPolicyAdvice,
    localHighlights,
    communityPosts,
    hybridSummary,
    kgSummary,
    companyIntel,
    routePlan,
    currentCity,
    currentDestination,
    purpose,
    arrivalDate,
    arrivalTime,
    eventDate,
    eventTime,
    boardingTime,
    arrivalHub,
    needsLodging,
    checkIn,
    days,
    tier,
    eligibility,
    userDraftPostText,
    rawPostText,
    postSource,
    allowRemoteExtract,
    routeModeHint,
    v5DispatchResult,
    venuePulse,
    activeShareCard,
    planRef,
    revision,
    rulesetVersion,
    claims,
    verdicts,
    cards,
    providers,
    coverage,
    planStatus,
    lastExtractionInvocations,
    lastLlmReused,
    lastRecalcMs,
    catalog,
    venueScenes,
    experienceList,
    submitting,
    slowWaitHint,
    recalculating,
    enriching,
    errorMessage,
    sessionRecoveryNotice,
    timelineClampNotice,
    hasPlan,
    claimPairs,
    lightSummary,
    buildVisitContext,
    enforceBoardingClamp,
    loadDemoFixture,
    ensureCatalogLoaded,
    submitIntentOrchestration,
    dispatchV5Route,
    refreshShareCard,
    loadVenuePulse,
    submitQuickPulse,
    generateShareCard,
    submitVerifyAndBuild,
    verifySingleCommunityPost,
    triggerRecalculate,
    loadVenueAndExperiences,
    openEvidenceByClaim,
    openEvidenceByCard,
    closeEvidenceDrawer,
  };
});
