<script setup lang="ts">
import { computed, ref } from "vue";
import { domToPng } from "modern-screenshot";
import {
  Droplets,
  Thermometer,
  ExternalLink,
  Download,
  Share2,
  Loader2,
  ArrowRight,
  ChevronDown,
  ChevronUp,
  History,
  MessageSquareMore,
} from "lucide-vue-next";
import { usePlanStore } from "../stores/usePlanStore";
import type { Card } from "../types/api";
import { STAGE3_LABEL } from "../utils/labels";

const store = usePlanStore();
const selectedSlotIdx = ref(0);
const activeStage = ref<"before_departure" | "on_arrival" | "interview_day">("interview_day");
const showReasoning = ref(false);
const portableRef = ref<HTMLElement | null>(null);
const exportingPng = ref(false);
const exportNotice = ref<string | null>(null);

type WeatherKind = "sunny" | "cloudy" | "rainy" | "thunder" | "snow";

function classifyWeather(desc: string | null | undefined): WeatherKind {
  const text = desc ?? "";
  if (/(雷|暴|thunder|storm)/i.test(text)) return "thunder";
  if (/(雪|冰雹|snow|sleet)/i.test(text)) return "snow";
  if (/(雨|阵雨|小雨|中雨|大雨|rain|shower)/i.test(text)) return "rainy";
  if (/(云|阴|雾|霾|cloud|overcast|fog)/i.test(text)) return "cloudy";
  return "sunny";
}

const weatherSlots = computed(() => {
  const ws = store.weatherSnapshot;
  if (!ws) return [];
  const list = ws.hourly ?? [];
  if (list.length === 0) {
    return [
      {
        label: "实时",
        time: ws.time ?? store.eventDate,
        temp: ws.temperature_2m,
        apparent: ws.apparent_temperature,
        rain: ws.precipitation_probability,
        desc: ws.description ?? "多云",
      },
    ];
  }
  const sameDay = list.filter((h) => (h.time ?? "").startsWith(store.eventDate));
  const pool = sameDay.length >= 4 ? sameDay : list.slice(0, 24);
  const step = Math.max(1, Math.floor(pool.length / 4));
  return pool
    .filter((_, i) => i % step === 0)
    .slice(0, 4)
    .map((h) => ({
      label: (h.time ?? "").slice(11, 16) || "时段",
      time: h.time ?? "",
      temp: h.temperature_2m ?? ws.temperature_2m,
      apparent: h.apparent_temperature ?? ws.apparent_temperature,
      rain: h.precipitation_probability ?? ws.precipitation_probability,
      desc: h.description ?? ws.description ?? "多云",
    }));
});

const activeWeather = computed(() => {
  if (weatherSlots.value.length === 0) return null;
  return weatherSlots.value[Math.min(selectedSlotIdx.value, weatherSlots.value.length - 1)];
});

const activeWeatherKind = computed<WeatherKind>(() =>
  classifyWeather(activeWeather.value?.desc)
);

const wearAdvice = computed(() => {
  return (
    store.cards?.interview_day.wear[0]?.detail ??
    "按当日体感温度分层穿搭，室内外温差大建议备一件轻便外套。"
  );
});

// 优先展示后端 LangGraph memory_recall_node 真正主动召回的历史相似记忆；若尚未触发则回退跨月摘要
const activeRecalledMemories = computed(() => store.recalledMemories ?? []);

const recalledPastRecap = computed(() => {
  if (activeRecalledMemories.value.length > 0) return null;
  const recaps = store.timelineSummary?.monthly_recaps ?? [];
  const currentMonth = store.eventDate.slice(0, 7);
  return recaps.find((r) => r.month !== currentMonth) ?? (recaps.length > 1 ? recaps[recaps.length - 1] : null);
});

// 优先使用后端记忆前置动态生成的单步自然追问（含来自历史记忆的选项）
const clarificationPrompt = computed(() => {
  if (store.clarification && store.clarification.options.length > 0) {
    return {
      question: store.clarification.question,
      chips: store.clarification.options.map((opt) => ({
        label: opt.label,
        append: opt.append_text,
        fromMemory: Boolean(opt.from_memory),
      })),
    };
  }
  const intent = store.parsedIntent;
  if (!intent) return null;
  if (intent.purpose === "interview" && !intent.target_company) {
    return {
      question: "还没告诉我具体去哪家公司，补充一下可立刻精准搜全网面经与门禁：",
      chips: [
        { label: "面试中兴算法岗", append: "目标公司是中兴通讯，面算法岗", fromMemory: false },
        { label: "面试华为南研所后端", append: "目标公司是华为南研所，面后端研发岗", fromMemory: false },
        { label: "面试润和软件", append: "目标公司是润和软件，面研发岗", fromMemory: false },
      ],
    };
  }
  if (intent.purpose === "interview" && !intent.target_role) {
    return {
      question: "顺便说下目标岗位，可以帮你精准搜对应岗位的面试方法与真题：",
      chips: [
        { label: "算法岗", append: "目标岗位是算法岗", fromMemory: false },
        { label: "后端研发", append: "目标岗位是后端研发", fromMemory: false },
        { label: "前端 / 全栈", append: "目标岗位是前端开发", fromMemory: false },
      ],
    };
  }
  return null;
});

async function applyClarification(appendText: string) {
  const base = store.userMessage.trim() || `我${store.eventDate}去南京软件谷云密城`;
  // 传入 continueEpisode=true 原地更新同一事件，彻底杜绝重复记账与草稿自召回
  await store.submitIntentOrchestration(`${base}，${appendText}`, false, true);
}

const stageTabs = computed(() => [
  { key: "before_departure" as const, label: "出发前准备" },
  { key: "on_arrival" as const, label: "抵达南京" },
  { key: "interview_day" as const, label: STAGE3_LABEL[store.purpose] },
]);

const activeStageItems = computed(() => {
  if (!store.cards) return [];
  const stage = store.cards[activeStage.value];
  return [
    ...stage.stay.map((card) => ({ dim: "住", card })),
    ...stage.travel.map((card) => ({ dim: "行", card })),
    ...stage.wear.map((card) => ({ dim: "穿", card })),
    ...stage.avoid.map((card) => ({ dim: "避", card })),
  ];
});

function cardTestId(card: Card): string | undefined {
  if (card.code === "SHUTTLE_CANDIDATE") return "shuttle-candidate";
  if (card.code === "USE_REGULAR_TRANSIT") return "regular-transit";
  return `action-card-${card.code}`;
}

function dotColor(light: Card["light"]): string {
  if (light === "green") return "bg-[#1D6A4A]";
  if (light === "yellow") return "bg-[#B36B19]";
  if (light === "red") return "bg-[#B63A35]";
  return "bg-[#194A3E]";
}

async function exportPortablePng() {
  if (!portableRef.value) return;
  exportingPng.value = true;
  exportNotice.value = null;
  try {
    const dataUrl = await domToPng(portableRef.value, {
      scale: 2,
      backgroundColor: "#F6F4EF",
    });
    const link = document.createElement("a");
    link.download = `赴面南京-${store.eventDate}.png`;
    link.href = dataUrl;
    link.click();
    exportNotice.value = "已保存高清随身指南长图。";
    window.setTimeout(() => (exportNotice.value = null), 3000);
  } catch {
    exportNotice.value = "导出受限时可点击「推送 / 日历」直接复制卡片。";
  } finally {
    exportingPng.value = false;
  }
}
</script>

<template>
  <div ref="portableRef" class="space-y-12">
    <!-- ========== 第 1 屏：动态气象雕塑（放第一位） + AI 核心判断（高留白非对称排版） ========== -->
    <section class="grid items-start gap-10 border-b border-[#E4DFD4] pb-11 lg:grid-cols-12">
      <!-- 左 5 栏：克制柔和的南京气候卡（单一建筑松绿/雾霭氛围，绝不刺眼霓虹） -->
      <div
        v-if="activeWeather"
        data-testid="weather-dashboard"
        class="relative overflow-hidden rounded-[24px] bg-[#194A3E] p-6 text-[#F6F4EF] shadow-[0_20px_50px_rgba(25,74,62,0.16)] lg:col-span-5"
      >
        <div class="flex items-start justify-between">
          <div>
            <div class="font-mono-num text-[11px] tracking-wider text-[#F6F4EF]/70 uppercase">
              NANJING · {{ store.eventDate }}
            </div>
            <div class="mt-2 flex items-baseline gap-3">
              <span class="font-editorial font-mono-num text-6xl font-medium tracking-tight text-white">
                {{ activeWeather.temp !== null && activeWeather.temp !== undefined ? `${Math.round(activeWeather.temp)}°` : "--" }}
              </span>
              <span class="text-base font-medium text-[#F6F4EF]/90">
                {{ activeWeather.desc }}
              </span>
            </div>
          </div>

          <!-- 极简动态气象图符 -->
          <div class="weather-glyph shrink-0" aria-hidden="true">
            <div v-if="activeWeatherKind === 'sunny'" class="css-sun" />
            <div v-else-if="activeWeatherKind === 'cloudy'" class="css-cloud" />
            <div v-else class="css-cloud">
              <span class="rain-drop d1" />
              <span class="rain-drop d2" />
              <span class="rain-drop d3" />
            </div>
          </div>
        </div>

        <div class="mt-5 flex items-center gap-5 border-t border-white/15 pt-4 text-xs text-[#F6F4EF]/80 font-mono-num">
          <span class="inline-flex items-center gap-1.5">
            <Thermometer class="h-3.5 w-3.5" />
            体感 {{ activeWeather.apparent !== null && activeWeather.apparent !== undefined ? `${activeWeather.apparent}°C` : "—" }}
          </span>
          <span class="inline-flex items-center gap-1.5">
            <Droplets class="h-3.5 w-3.5" />
            降水 {{ activeWeather.rain !== null && activeWeather.rain !== undefined ? `${activeWeather.rain}%` : "—" }}
          </span>
        </div>

        <!-- 4 个静谧时段切换 -->
        <div class="mt-4 grid grid-cols-4 gap-1.5">
          <button
            v-for="(slot, idx) in weatherSlots"
            :key="slot.time + idx"
            type="button"
            class="rounded-xl px-2 py-1.5 text-center font-mono-num text-[11px] transition cursor-pointer"
            :class="
              selectedSlotIdx === idx
                ? 'bg-white text-[#194A3E] font-semibold'
                : 'bg-white/10 text-[#F6F4EF]/80 hover:bg-white/20'
            "
            @click="selectedSlotIdx = idx"
          >
            <div>{{ slot.label }}</div>
            <div class="mt-0.5 text-xs">
              {{ slot.temp !== null && slot.temp !== undefined ? `${Math.round(slot.temp)}°` : "--" }}
            </div>
          </button>
        </div>

        <p class="mt-4 text-xs leading-5 text-[#F6F4EF]/85">
          {{ wearAdvice }}
        </p>
      </div>

      <!-- 右 7 栏：编辑级大字判断 + 长记忆召回 + 不完备短句轻量追问（彻底无框！） -->
      <div class="flex flex-col justify-between space-y-6 lg:col-span-7">
        <div class="space-y-4">
          <!-- 非南京城市诚实边界提示（绝不把上海/杭州误当公司或乱推南京接驳） -->
          <div
            v-if="store.parsedIntent && store.parsedIntent.city_supported === false"
            data-testid="city-boundary-banner"
            class="border-l-2 border-[#B36B19] bg-[#FDF4E7] px-4 py-3 text-xs leading-6 text-[#6F410D]"
          >
            <strong>城市服务边界提示：</strong>
            你提到的是「{{ store.parsedIntent.requested_city }}」——当前本地交通接驳与政策深度覆盖<strong>南京软件谷（云密城）</strong>，暂不推荐南京本地接驳路线；已为你召回跨城通用历史经验与目标岗位面经。
          </div>

          <!-- 长记忆主动召回区：显式「上次经验 → 本次调整」对比 -->
          <div
            v-if="activeRecalledMemories.length > 0"
            data-testid="memory-recall-strip"
            class="space-y-2.5 border-l-2 border-[#194A3E] bg-[#E9F1EE]/65 px-4 py-3.5 text-xs text-[#194A3E]"
          >
            <div class="flex items-center justify-between gap-2">
              <span class="inline-flex items-center gap-1.5 font-semibold">
                <History class="h-3.5 w-3.5 shrink-0" />
                已从长期记忆库主动召回 {{ activeRecalledMemories.length }} 条相似经历，并据以调整本次方案
              </span>
              <button
                type="button"
                class="shrink-0 font-semibold underline underline-offset-2 cursor-pointer"
                @click="store.showMemoryDrawer = true"
              >
                多月复盘 →
              </button>
            </div>
            <ul class="space-y-2 text-[#163D33]">
              <li v-for="mem in activeRecalledMemories" :key="mem.episode_id" class="leading-5">
                <div>
                  <span class="font-mono-num font-semibold">[{{ mem.month_key }} · {{ mem.city }}]</span>
                  <span
                    v-if="mem.episode_status === 'completed_feedback'"
                    class="ml-1.5 rounded bg-[#194A3E] px-1.5 py-0.2 text-[10px] font-medium text-white"
                  >
                    亲历反馈
                  </span>
                  <span v-if="mem.target_company"> {{ mem.target_company }}</span>
                  <span v-if="mem.target_role">（{{ mem.target_role }}）</span>
                  <span class="text-[#194A3E]/75"> · {{ mem.match_reason }}</span>：{{ mem.reusable_lesson }}
                </div>
                <div
                  v-if="mem.applied_adjustment"
                  class="mt-0.5 pl-3 text-[11px] font-medium text-[#194A3E]"
                >
                  ↳ 本次调整：{{ mem.applied_adjustment }}
                </div>
              </li>
            </ul>
          </div>

          <div
            v-else-if="recalledPastRecap"
            data-testid="memory-recall-strip"
            class="flex flex-wrap items-center justify-between gap-2 border-l-2 border-[#194A3E] bg-[#E9F1EE]/65 px-3.5 py-2 text-xs text-[#194A3E]"
          >
            <span class="inline-flex items-center gap-1.5">
              <History class="h-3.5 w-3.5 shrink-0" />
              <span>
                已结合你的历史记忆（<strong>{{ recalledPastRecap.month }}</strong>
                <template v-if="recalledPastRecap.companies.length > 0">
                  · {{ recalledPastRecap.companies.join(" / ") }}
                </template>
                ）：{{ recalledPastRecap.highlight }}
              </span>
            </span>
            <button
              type="button"
              class="shrink-0 font-semibold underline underline-offset-2 cursor-pointer"
              @click="store.showMemoryDrawer = true"
            >
              多月复盘 →
            </button>
          </div>

          <div class="flex flex-wrap items-center gap-3 text-xs">
            <span class="font-semibold tracking-wider text-[#194A3E] uppercase">事件全量排查结论</span>
            <span v-if="store.companyIntel" class="text-[#CEC7B9]">/</span>
            <button
              v-if="store.companyIntel"
              type="button"
              class="font-medium text-[#534F49] underline decoration-[#CEC7B9] underline-offset-4 hover:text-[#194A3E] cursor-pointer"
              @click="store.goSection('community')"
            >
              {{ store.companyIntel.company_name }}
              <template v-if="store.parsedIntent?.target_role">
                · {{ store.parsedIntent.target_role }}
              </template>
            </button>
          </div>

          <p
            v-if="store.hybridSummary"
            data-testid="hybrid-summary"
            class="max-w-[64ch] whitespace-pre-line text-[15px] leading-[1.85] text-[#161614]"
          >
            {{ store.hybridSummary }}
          </p>

          <!-- 不完备短句的自然语言轻量追问（只在信息不全时出现，点一下即补全重路由） -->
          <div
            v-if="clarificationPrompt"
            data-testid="clarification-strip"
            class="space-y-2 border-t border-dashed border-[#D8D2C5] pt-3.5 text-xs"
          >
            <div class="flex items-center gap-1.5 text-[#534F49]">
              <MessageSquareMore class="h-3.5 w-3.5 text-[#194A3E]" />
              <span>{{ clarificationPrompt.question }}</span>
            </div>
            <div class="flex flex-wrap gap-2">
              <button
                v-for="chip in clarificationPrompt.chips"
                :key="chip.label"
                type="button"
                :disabled="store.orchestrating"
                class="inline-flex items-center gap-1.5 rounded-full border px-3 py-1 font-medium transition disabled:opacity-40 cursor-pointer"
                :class="
                  chip.fromMemory
                    ? 'border-[#194A3E] bg-[#E9F1EE] text-[#194A3E] hover:bg-[#dcebe5]'
                    : 'border-[#D8D2C5] bg-white text-[#161614] hover:border-[#194A3E] hover:text-[#194A3E]'
                "
                @click="applyClarification(chip.append)"
              >
                <span>+ {{ chip.label }}</span>
                <span v-if="chip.fromMemory" class="text-[10px] opacity-80">· 来自记忆</span>
              </button>
            </div>
          </div>
        </div>

        <!-- 三个直观去向链接 + 折叠式核验来源明细 -->
        <div class="space-y-3 border-t border-[#E4DFD4] pt-5">
          <div class="flex flex-wrap items-center gap-x-6 gap-y-2 text-xs font-medium">
            <button
              type="button"
              class="inline-flex items-center gap-1 text-[#194A3E] hover:underline cursor-pointer"
              @click="store.goSection('route')"
            >
              查看地铁与公里数路线
              <ArrowRight class="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              class="inline-flex items-center gap-1 text-[#194A3E] hover:underline cursor-pointer"
              @click="store.goSection('budget')"
            >
              核对花销预算（预计 ¥{{ store.budgetTotal }}）
              <ArrowRight class="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              class="inline-flex items-center gap-1 text-[#534F49] hover:text-[#161614] hover:underline cursor-pointer"
              @click="store.goSection('community')"
            >
              小红书 / 牛客鉴别（{{ store.lightSummary.red }} 项避坑）
              <ArrowRight class="h-3.5 w-3.5" />
            </button>
          </div>

          <div v-if="store.routingTrace.length > 0">
            <button
              type="button"
              class="inline-flex items-center gap-1 text-[11px] text-[#888278] hover:text-[#161614] cursor-pointer"
              @click="showReasoning = !showReasoning"
            >
              <span>
                已核验 {{ store.routingTrace.length }} 项数据源
                <template v-if="store.kgSummary">
                  · 后端知识图谱 {{ store.kgSummary.node_count }} 节点辅助研判
                </template>
              </span>
              <ChevronUp v-if="showReasoning" class="h-3.5 w-3.5" />
              <ChevronDown v-else class="h-3.5 w-3.5" />
            </button>

            <div
              v-if="showReasoning"
              data-testid="thought-chain"
              class="mt-3 space-y-2 border-l-2 border-[#E4DFD4] pl-4 text-xs text-[#534F49]"
            >
              <div
                v-if="store.graphNodes.length > 0"
                class="font-mono-num text-[11px] text-[#194A3E]"
              >
                执行图路由：{{ store.graphNodes.join(" → ") }}
              </div>
              <div
                v-for="step in store.routingTrace"
                :key="step.step"
                class="flex items-baseline justify-between gap-4"
              >
                <span>
                  <strong class="font-medium text-[#161614]">{{ step.label }}</strong> — {{ step.detail }}
                </span>
                <span class="font-mono-num shrink-0 text-[11px] text-[#888278]">{{ step.duration_ms }}ms</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- ========== 第 2 屏：杂志双栏（左：住宿补贴三步；右：吃住落脚） ========== -->
    <section
      v-if="store.hotelPolicyAdvice || store.localHighlights"
      class="grid gap-12 border-b border-[#E4DFD4] pb-11 md:grid-cols-2"
    >
      <div v-if="store.hotelPolicyAdvice" data-testid="hotel-policy-card" class="space-y-5">
        <div>
          <h3 class="font-editorial text-xl font-semibold text-[#161614]">住宿与自订酒店政策</h3>
          <p class="mt-1.5 text-xs leading-6 text-[#534F49]">
            {{ store.hotelPolicyAdvice.summary }}
          </p>
        </div>

        <ol class="space-y-5">
          <li
            v-for="(tier, idx) in store.hotelPolicyAdvice.tiers"
            :key="tier.title"
            class="flex gap-4"
          >
            <span class="font-mono-num mt-0.5 text-xs font-semibold text-[#194A3E]">
              0{{ idx + 1 }}
            </span>
            <div class="space-y-1">
              <div class="text-sm font-semibold text-[#161614]">{{ tier.title }}</div>
              <p class="text-xs leading-6 text-[#534F49]">{{ tier.detail }}</p>
              <div v-if="tier.sources && tier.sources.length > 0" class="flex flex-wrap gap-3 pt-0.5">
                <a
                  v-for="src in tier.sources"
                  :key="src.title"
                  :href="src.url ?? '#'"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="inline-flex items-center gap-1 text-[11px] text-[#194A3E] underline decoration-[#194A3E]/30 underline-offset-2 hover:decoration-[#194A3E]"
                >
                  <span>{{ src.title }}</span>
                  <ExternalLink v-if="src.url" class="h-3 w-3" />
                </a>
              </div>
            </div>
          </li>
        </ol>
      </div>

      <div
        v-if="store.localHighlights"
        data-testid="local-highlights-card"
        class="space-y-6 md:border-l md:border-[#E4DFD4] md:pl-10"
      >
        <div>
          <h3 class="font-editorial text-xl font-semibold text-[#161614]">云密城周边吃住</h3>
          <p class="mt-1.5 text-xs leading-6 text-[#534F49]">
            {{ store.localHighlights.reputation }}
          </p>
        </div>

        <div class="space-y-2">
          <div class="text-xs font-semibold tracking-wider text-[#194A3E] uppercase">实惠吃喝</div>
          <ul class="space-y-1.5 text-xs leading-6 text-[#35332F]">
            <li v-for="f in store.localHighlights.food" :key="f">· {{ f }}</li>
          </ul>
        </div>

        <div class="space-y-2">
          <div class="text-xs font-semibold tracking-wider text-[#194A3E] uppercase">高性价比住宿区</div>
          <ul class="space-y-1.5 text-xs leading-6 text-[#35332F]">
            <li v-for="l in store.localHighlights.lodging" :key="l">· {{ l }}</li>
          </ul>
        </div>
      </div>
    </section>

    <!-- ========== 第 3 屏：轻量单阶段随身清单（一次只看 1 阶段） ========== -->
    <section v-if="store.cards" data-testid="portable-fumian-card" class="space-y-6">
      <div class="flex flex-wrap items-center justify-between gap-4">
        <div class="flex flex-wrap items-baseline gap-6">
          <h3 class="font-editorial text-xl font-semibold text-[#161614]">随身赴面清单</h3>
          <div class="flex items-center gap-4 text-xs">
            <button
              v-for="tab in stageTabs"
              :key="tab.key"
              type="button"
              class="border-b-2 pb-1 transition cursor-pointer"
              :class="
                activeStage === tab.key
                  ? 'border-[#194A3E] font-semibold text-[#161614]'
                  : 'border-transparent text-[#888278] hover:text-[#161614]'
              "
              @click="activeStage = tab.key"
            >
              {{ tab.label }}
            </button>
          </div>
        </div>

        <div class="flex items-center gap-2 text-xs">
          <button
            data-testid="export-png-btn"
            type="button"
            :disabled="exportingPng"
            class="btn-stone inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 font-medium cursor-pointer"
            @click="exportPortablePng()"
          >
            <Loader2 v-if="exportingPng" class="h-3.5 w-3.5 animate-spin" />
            <Download v-else class="h-3.5 w-3.5" />
            保存长图
          </button>
          <button
            data-testid="open-push-modal"
            type="button"
            class="btn-pine inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 font-medium cursor-pointer"
            @click="store.showPushModal = true"
          >
            <Share2 class="h-3.5 w-3.5" />
            推送 / 日历
          </button>
        </div>
      </div>

      <p v-if="exportNotice" class="text-xs text-[#1D6A4A]">{{ exportNotice }}</p>

      <div class="divide-y divide-[#E4DFD4] border-t border-[#E4DFD4]">
        <article
          v-for="row in activeStageItems"
          :key="row.card.id"
          :data-testid="cardTestId(row.card)"
          class="flex flex-col justify-between gap-2 py-4 sm:flex-row sm:items-start"
        >
          <div class="flex items-start gap-3.5">
            <span
              class="mt-2 h-2 w-2 shrink-0 rounded-full"
              :class="dotColor(row.card.light)"
            />
            <div class="space-y-1">
              <div class="flex items-baseline gap-2">
                <span class="text-xs font-semibold text-[#194A3E]">{{ row.dim }}</span>
                <h4 class="text-sm font-semibold text-[#161614]">{{ row.card.title }}</h4>
              </div>
              <p
                class="max-w-[66ch] text-xs leading-6 text-[#534F49]"
                :data-testid="
                  row.card.code === 'SHUTTLE_CANDIDATE' || row.card.code === 'USE_REGULAR_TRANSIT'
                    ? 'shuttle-reason'
                    : undefined
                "
              >
                {{ row.card.detail }}
              </p>
              <p
                v-if="row.card.action && row.card.action !== row.card.detail"
                class="text-xs font-medium text-[#194A3E]"
              >
                建议：{{ row.card.action }}
              </p>
            </div>
          </div>

          <button
            v-if="row.card.evidence.length > 0 || row.card.claim_ids.length > 0"
            type="button"
            class="shrink-0 self-start text-xs font-medium text-[#534F49] underline decoration-[#CEC7B9] underline-offset-4 hover:text-[#194A3E] cursor-pointer"
            @click="store.openEvidenceByCard(row.card.id, row.card.claim_ids[0])"
          >
            查看官方依据
          </button>
        </article>
      </div>
    </section>
  </div>
</template>

<style scoped>
.weather-glyph {
  position: relative;
  width: 52px;
  height: 48px;
}
.css-sun {
  width: 34px;
  height: 34px;
  border-radius: 9999px;
  background: radial-gradient(circle, #FDE68A 20%, #EAB308 100%);
  box-shadow: 0 0 22px rgba(253, 224, 71, 0.45);
  animation: pulse-sun 4s ease-in-out infinite;
}
.css-cloud {
  position: relative;
  top: 15px;
  width: 46px;
  height: 18px;
  border-radius: 9999px;
  background: rgba(246, 244, 239, 0.92);
  animation: float-cloud 4.5s ease-in-out infinite;
}
.css-cloud::before {
  content: "";
  position: absolute;
  top: -10px;
  left: 8px;
  width: 20px;
  height: 20px;
  border-radius: 9999px;
  background: rgba(246, 244, 239, 0.95);
}
.css-cloud::after {
  content: "";
  position: absolute;
  top: -6px;
  right: 8px;
  width: 14px;
  height: 14px;
  border-radius: 9999px;
  background: rgba(246, 244, 239, 0.92);
}
.rain-drop {
  position: absolute;
  bottom: -12px;
  width: 2.5px;
  height: 8px;
  border-radius: 9999px;
  background: #A7F3D0;
  animation: fall-rain 1.2s linear infinite;
}
.rain-drop.d1 { left: 10px; animation-delay: 0s; }
.rain-drop.d2 { left: 22px; animation-delay: 0.4s; }
.rain-drop.d3 { left: 34px; animation-delay: 0.8s; }

@keyframes pulse-sun {
  0%, 100% { transform: scale(1); }
  50% { transform: scale(1.06); }
}
@keyframes float-cloud {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-3px); }
}
@keyframes fall-rain {
  0% { transform: translateY(0); opacity: 1; }
  100% { transform: translateY(10px); opacity: 0; }
}
</style>
