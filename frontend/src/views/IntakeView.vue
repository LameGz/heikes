<script setup lang="ts">
import { ArrowRight, Loader2, AlertCircle } from "lucide-vue-next";
import { usePlanStore } from "../stores/usePlanStore";

const store = usePlanStore();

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

async function runPrompt(prompt: string) {
  store.useLiveLlm = true;
  store.autoFetchCommunity = true;
  await store.submitIntentOrchestration(prompt, false);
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

        <!-- 纯净单一纸面输入框（无发光、无复选框堆砌） -->
        <div class="editorial-sheet p-3 sm:p-4">
          <textarea
            data-testid="intent-input"
            v-model="store.userMessage"
            rows="3"
            maxlength="2000"
            placeholder="例如：我下周一上午10点去云密城面试中兴研发，周六从南京南站到，自己订酒店住两晚有补贴吗？"
            class="w-full resize-none bg-transparent px-2 py-1 text-[15px] leading-7 text-[#161614] placeholder:text-[#A09A90] focus:outline-none"
            @keydown="handleKeydown"
          />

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
              @click="runPrompt(item.prompt)"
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
