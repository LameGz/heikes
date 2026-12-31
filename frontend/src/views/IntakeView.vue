<script setup lang="ts">
import { ref } from "vue";
import { ArrowRight, Loader2, AlertCircle, FileSearch } from "lucide-vue-next";
import { usePlanStore } from "../stores/usePlanStore";
import type { RouteModeHint } from "../types/api";

const store = usePlanStore();
const showQuoteBox = ref(false);
const lastDispatchedText = ref("");

const modePills: { id: RouteModeHint; label: string }[] = [
  { id: "auto", label: "智能路由" },
  { id: "verify", label: "核验帖子 / 政策" },
  { id: "social", label: "查现场 / 求证" },
  { id: "guide", label: "安排出行攻略" },
];

const examples = [
  {
    id: "interview_demo",
    tag: "算法面试",
    label: "周一去云密城面试中兴算法岗，自订酒店有补贴吗？",
    prompt:
      "一键示范：我下周一上午10点去南京软件谷云密城面试中兴算法岗，周六从南京南站到，计划周一8点坐接驳车。自己订酒店住两晚南京有补贴吗？顺便帮我全网搜一下小红书和牛客的经验帖鉴别真假，看看周边吃什么实惠。",
  },
  {
    id: "exam_trip",
    tag: "线下笔试",
    label: "下周一来软件谷考笔试，从南京南站怎么走最省心？",
    prompt:
      "我下周一上午9点半去南京软件谷云密城附近参加线下笔试考试，周日傍晚从南京南站到，需要自订酒店住一晚，帮我看看地铁接驳怎么走、当天降温穿什么合适。",
  },
  {
    id: "hackathon_weekend",
    tag: "周末参赛",
    label: "周日来云密城打黑客松，周末还有免费接驳车吗？",
    prompt:
      "我周日来南京软件谷云密城打黑客松比赛，南京南站抵达，需要住一晚，看看周日有没有免费接驳车、自订酒店怎么选和周边实惠快餐。",
  },
  {
    id: "short_incomplete",
    tag: "短句速查",
    label: "明天去南京面试，帮我排查天气、吃住和经验",
    prompt: "我明天早上9点去南京软件谷面试，帮我排查一下周边全量信息，天气怎么样、吃什么住哪，顺便看看经验。",
  },
];

function toggleQuoteBox() {
  showQuoteBox.value = !showQuoteBox.value;
  if (!showQuoteBox.value) {
    store.userDraftPostText = "";
  }
}

async function runPrompt(prompt: string, forceFullWorkbench = false) {
  if (store.orchestrating) return;
  const text = prompt.trim();
  if (!text) {
    store.errorMessage = "请先输入一句话描述你的问题、帖子或出行计划。";
    return;
  }
  store.userMessage = text;
  // 所有用户输入（含 guide 模式）统一先经 v5 Stage 0 路由器守卫，杜绝绕过“别保存”或跨片区保护！
  if (!forceFullWorkbench) {
    const res = await store.dispatchV5Route(text);
    // 路由失败时明确报错，绝不静默回退旧编排！
    if (!res) return;
    lastDispatchedText.value = text;
    const blockLegacy =
      res.route.primary_route !== "GUIDE" ||
      res.route.control_action === "CLARIFY" ||
      res.route.control_action === "UNSUPPORTED" ||
      res.decision_id.startsWith("ephemeral:") ||
      res.route.reasons.includes("USER_CONTROL_NO_SAVE") ||
      res.route.reasons.includes("HYPOTHETICAL_SIMULATION_ONLY") ||
      res.route.reasons.includes("FOR_OTHER_PERSON_NO_WRITE") ||
      res.route.reasons.includes("NANJING_NON_YUNMICHENG_DISTRICT") ||
      (res.route.capabilities?.venue_ops === "unsupported" &&
        res.route.capabilities?.policy === "available");
    if (blockLegacy) {
      return;
    }
  }
  store.v5DispatchResult = null;
  store.useLiveLlm = true;
  store.autoFetchCommunity = true;
  await store.submitIntentOrchestration(text, false);
}

function canUpgradeToFullWorkbench(): boolean {
  const res = store.v5DispatchResult;
  if (!res) return false;
  if (
    res.decision_id.startsWith("ephemeral:") ||
    res.route.control_action === "CLARIFY" ||
    res.route.control_action === "UNSUPPORTED" ||
    res.route.reasons.includes("USER_CONTROL_NO_SAVE") ||
    res.route.reasons.includes("HYPOTHETICAL_SIMULATION_ONLY") ||
    res.route.reasons.includes("FOR_OTHER_PERSON_NO_WRITE") ||
    res.route.reasons.includes("NANJING_NON_YUNMICHENG_DISTRICT")
  ) {
    return false;
  }
  return true;
}

async function upgradeToFullWorkbench() {
  const current = store.userMessage.trim();
  // 若用户改过输入框文字，严禁跳过新文本的 v5 守卫，强制重新走 v5 路由校验！
  if (!canUpgradeToFullWorkbench() || current !== lastDispatchedText.value) {
    await runPrompt(current, false);
    return;
  }
  await runPrompt(lastDispatchedText.value, true);
}

function handleKeydown(e: KeyboardEvent) {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    void runPrompt(store.userMessage);
  }
}
</script>

<template>
  <div class="flex min-h-screen flex-col justify-between bg-[#F6F4EF] text-[#161614]">
    <!-- 顶部极简刊头 -->
    <header class="mx-auto flex w-full max-w-[1280px] items-center justify-between px-6 py-7 sm:px-10">
      <div class="flex items-baseline gap-3">
        <span class="font-editorial text-xl font-bold tracking-tight text-[#161614]">
          赴面 · 南京
        </span>
        <span class="hidden text-xs tracking-wider text-[#888278] sm:inline">
          NANJING SOFTWARE VALLEY GUIDE
        </span>
      </div>

      <div class="flex items-center gap-6 text-xs font-medium">
        <button
          v-if="store.hasPlan"
          type="button"
          class="inline-flex items-center gap-1.5 text-[#194A3E] hover:underline cursor-pointer"
          @click="store.goSection('overview')"
        >
          返回当前行程
          <ArrowRight class="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          class="text-[#534F49] transition hover:text-[#161614] cursor-pointer"
          @click="store.goSection('venue')"
        >
          云密城现场
        </button>
      </div>
    </header>

    <!-- 非对称杂志分栏主视觉（左：大字留白与对话入口；右：澄澈建筑原画帧） -->
    <main class="mx-auto grid w-full max-w-[1280px] flex-1 items-center gap-12 px-6 py-4 sm:px-10 lg:grid-cols-12 lg:gap-16">
      <!-- 左 7 栏：编辑排版 + 纯净输入 -->
      <div class="space-y-8 lg:col-span-7">
        <div class="space-y-4">
          <div class="text-xs font-medium tracking-[0.14em] text-[#194A3E] uppercase">
            面试 · 考试 · 参赛 · 会议
          </div>
          <h1 class="font-editorial text-4xl font-semibold leading-[1.18] text-[#161614] sm:text-5xl lg:text-[54px]">
            来南京办正事，<br />
            说一句就行。
          </h1>
          <p class="max-w-[52ch] text-[15px] leading-7 text-[#534F49]">
            不用填一堆表格。告诉我什么时候到、去哪家公司或考场，系统替你核清天气、地铁接驳、住宿补贴、预算花销与小红书 / 牛客真实经验。
          </p>
        </div>

        <!-- 纯净单一纸面输入框 + 轻量路由模式胶囊 + 独立原帖引用区（彻底防引用污染本人行程） -->
        <div class="editorial-sheet p-3 sm:p-4">
          <div class="mb-2 flex flex-wrap items-center justify-between gap-2 border-b border-[#ECE7DD] pb-2.5">
            <div class="flex flex-wrap gap-1.5 text-[11px]">
              <button
                v-for="pill in modePills"
                :key="pill.id"
                :data-testid="`route-mode-${pill.id}`"
                type="button"
                class="rounded-full border px-2.5 py-0.5 transition cursor-pointer"
                :class="
                  store.routeModeHint === pill.id
                    ? 'border-[#194A3E] bg-[#194A3E] text-white'
                    : 'border-[#E4DFD4] bg-white text-[#534F49] hover:border-[#194A3E]'
                "
                @click="store.routeModeHint = pill.id"
              >
                {{ pill.label }}
              </button>
            </div>

            <button
              data-testid="toggle-quote-box"
              type="button"
              class="inline-flex items-center gap-1 text-[11px] font-medium text-[#194A3E] hover:underline cursor-pointer"
              @click="toggleQuoteBox()"
            >
              <FileSearch class="h-3.5 w-3.5" />
              {{ showQuoteBox ? "收起原帖栏" : "粘贴原帖核验" }}
            </button>
          </div>

          <textarea
            data-testid="intent-input"
            v-model="store.userMessage"
            rows="3"
            maxlength="2000"
            placeholder="例如：小红书说宁青驿站可以连住60天是真的吗？或：我下周一上午10点去云密城面试中兴研发，从南京南站怎么走？"
            class="w-full resize-none bg-transparent px-2 py-1 text-[15px] leading-7 text-[#161614] placeholder:text-[#A09A90] focus:outline-none"
            @keydown="handleKeydown"
          />

          <div v-if="showQuoteBox" class="mt-2 border-t border-dashed border-[#DFD9CC] pt-2.5">
            <label class="mb-1 block text-[11px] font-medium text-[#888278]">
              独立原帖引用区（仅用于真伪/政策/引流核验，绝不混入你的个人行程条件）
            </label>
            <textarea
              data-testid="quoted-post-input"
              v-model="store.userDraftPostText"
              rows="3"
              maxlength="4000"
              placeholder="把小红书、牛客等攻略原文粘贴到这里…"
              class="editorial-input w-full rounded-xl p-2.5 text-xs leading-5"
            />
          </div>

          <div class="mt-2 flex items-center justify-between border-t border-[#ECE7DD] pt-3">
            <span class="text-xs text-[#888278]">
              按 Enter 发送 · 自动查询天气、地铁与社区核验
            </span>
            <button
              data-testid="intent-submit"
              type="button"
              :disabled="store.orchestrating"
              class="btn-pine inline-flex items-center gap-2 rounded-full px-6 py-2.5 text-sm font-medium disabled:opacity-55 cursor-pointer"
              @click="runPrompt(store.userMessage)"
            >
              <Loader2 v-if="store.orchestrating" class="h-4 w-4 animate-spin" />
              <span>{{ store.orchestrating ? "正在安排…" : "开始规划" }}</span>
              <ArrowRight v-if="!store.orchestrating" class="h-4 w-4" />
            </button>
          </div>

          <div
            v-if="store.errorMessage"
            data-testid="intake-error"
            class="mt-3 flex items-center gap-2 border-t border-[#ECE7DD] pt-3 text-xs text-[#B63A35]"
          >
            <AlertCircle class="h-4 w-4 shrink-0" />
            <span>{{ store.errorMessage }}</span>
          </div>

          <p
            v-if="store.slowWaitHint"
            data-testid="slow-wait-hint"
            class="mt-2.5 text-xs text-[#888278]"
          >
            正在为你查南京实时天气、地铁接驳、公司资料与社区经验，请稍候数秒…
          </p>

          <!-- MVP v5 极速路由决策卡（纯核验/政策/实况秒出结论，不强造虚假行程） -->
          <div
            v-if="store.v5DispatchResult"
            data-testid="v5-dispatch-card"
            class="mt-4 space-y-3 rounded-2xl border border-[#194A3E]/25 bg-[#F8FBF9] p-4 text-xs"
          >
            <div class="flex flex-wrap items-center justify-between gap-2">
              <span class="rounded-full bg-[#194A3E] px-2.5 py-0.5 text-[11px] font-medium text-white">
                路由：{{ store.v5DispatchResult.route.primary_route }}
              </span>
              <span class="font-mono-num text-[11px] text-[#888278]">
                {{ store.v5DispatchResult.latency_ms }} ms · 零幻觉规则引擎
              </span>
            </div>
            <div class="text-sm font-semibold text-[#161614]">
              {{ store.v5DispatchResult.headline }}
            </div>
            <p class="leading-6 text-[#35332F]">
              {{ store.v5DispatchResult.direct_answer }}
            </p>
            <div
              v-if="store.v5DispatchResult.evidence.l1_rules.length > 0"
              class="space-y-1.5 border-t border-[#E4DFD4] pt-2.5"
            >
              <div
                v-for="item in store.v5DispatchResult.evidence.l1_rules"
                :key="item.claim_id"
                class="flex items-start gap-2"
              >
                <span
                  class="mt-1 h-2 w-2 shrink-0 rounded-full"
                  :class="
                    item.light === 'red'
                      ? 'bg-[#B63A35]'
                      : item.light === 'yellow'
                        ? 'bg-[#B36B19]'
                        : 'bg-[#1D6A4A]'
                  "
                />
                <span>
                  <strong class="text-[#161614]">“{{ item.quote }}”</strong>：{{ item.action }}
                </span>
              </div>
            </div>
            <div class="flex flex-wrap items-center gap-2 pt-1">
              <button
                v-if="canUpgradeToFullWorkbench()"
                data-testid="upgrade-to-workbench-btn"
                type="button"
                class="btn-pine rounded-full px-3.5 py-1.5 text-[11px] font-medium cursor-pointer"
                @click="upgradeToFullWorkbench()"
              >
                基于此结论生成完整出行工作台 →
              </button>
              <button
                type="button"
                class="btn-stone rounded-full px-3 py-1.5 text-[11px] font-medium cursor-pointer"
                @click="store.v5DispatchResult = null"
              >
                收起
              </button>
            </div>
          </div>
        </div>

        <!-- 4 句安静的示例提问（细线列表，一点即发） -->
        <div class="space-y-2 pt-1">
          <div class="text-[11px] font-medium tracking-wider text-[#888278] uppercase">
            或者直接点一句试试
          </div>
          <div class="divide-y divide-[#E4DFD4] border-t border-b border-[#E4DFD4]">
            <button
              v-for="item in examples"
              :key="item.id"
              :data-testid="`quick-prompt-${item.id}`"
              type="button"
              :disabled="store.orchestrating"
              class="group flex w-full items-center justify-between gap-4 py-3 text-left transition hover:bg-[#EFECE4]/60 disabled:opacity-50 cursor-pointer px-1"
              @click="runPrompt(item.prompt, true)"
            >
              <div class="flex items-baseline gap-3">
                <span class="shrink-0 text-[11px] font-semibold text-[#194A3E]">
                  {{ item.tag }}
                </span>
                <span class="text-sm text-[#35332F] group-hover:text-[#161614]">
                  {{ item.label }}
                </span>
              </div>
              <ArrowRight class="h-3.5 w-3.5 shrink-0 text-[#A09A90] transition group-hover:translate-x-0.5 group-hover:text-[#194A3E]" />
            </button>
          </div>
        </div>
      </div>

      <!-- 右 5 栏：画廊级全高插画框架（不再盖脏黑色渐变） -->
      <div class="hidden lg:col-span-5 lg:block">
        <figure class="overflow-hidden rounded-[28px] border border-[#E4DFD4] bg-white p-2.5 shadow-[0_24px_60px_rgba(22,22,20,0.08)]">
          <div class="overflow-hidden rounded-[20px]">
            <img
              src="/images/hero-nanjing-yunmicheng.jpg"
              alt="中国（南京）软件谷 · 云密城清晨"
              class="h-[540px] w-full object-cover object-center transition duration-700 hover:scale-[1.02]"
            />
          </div>
          <figcaption class="flex items-center justify-between px-2 pt-3 pb-1 text-xs text-[#534F49]">
            <span class="font-medium text-[#161614]">中国（南京）软件谷 · 云密城</span>
            <span class="font-mono-num text-[11px] text-[#888278]">31.98°N · 118.76°E</span>
          </figcaption>
        </figure>
      </div>
    </main>

    <!-- 底部安静注脚 -->
    <footer class="mx-auto flex w-full max-w-[1280px] flex-wrap items-center justify-between gap-2 px-6 py-6 text-[11px] text-[#888278] sm:px-10">
      <span>2026 首届南京人才周黑客松 · AI + 生活服务</span>
      <span>个人原帖与联系方式绝不落库 · 政策核验均附南京官方出处</span>
    </footer>
  </div>
</template>
