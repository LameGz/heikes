<script setup lang="ts">
import { computed, ref } from "vue";
import { domToPng } from "modern-screenshot";
import {
  BedDouble,
  TrainFront,
  Shirt,
  ShieldAlert,
  FileSearch,
  Download,
  Share2,
  CloudSun,
  Loader2,
} from "lucide-vue-next";
import { usePlanStore } from "../stores/usePlanStore";
import QuickRecalcBar from "../components/QuickRecalcBar.vue";
import StatusBadge from "../components/StatusBadge.vue";
import PostInterviewRating from "../components/PostInterviewRating.vue";
import type { Card, StageCards } from "../types/api";
import { PURPOSE_LABEL, STAGE3_LABEL } from "../utils/labels";

defineProps<{
  hideRecalcBar?: boolean;
}>();

type StageKey = "before_departure" | "on_arrival" | "interview_day";

const store = usePlanStore();
const selectedStage = ref<StageKey | "all">("all");
const portableCardRef = ref<HTMLElement | null>(null);
const exportingPng = ref(false);
const exportNotice = ref<string | null>(null);

const stages = computed<{ key: StageKey; label: string; data: StageCards }[]>(() => {
  if (!store.cards) return [];
  return [
    {
      key: "before_departure",
      label: "阶段一 · 出发前",
      data: store.cards.before_departure,
    },
    {
      key: "on_arrival",
      label: "阶段二 · 抵达南京",
      data: store.cards.on_arrival,
    },
    {
      key: "interview_day",
      label: `阶段三 · ${STAGE3_LABEL[store.purpose]}`,
      data: store.cards.interview_day,
    },
  ];
});

const visibleStages = computed(() => {
  if (selectedStage.value === "all") return stages.value;
  return stages.value.filter((s) => s.key === selectedStage.value);
});

function cardTestId(card: Card): string | undefined {
  if (card.code === "SHUTTLE_CANDIDATE") return "shuttle-candidate";
  if (card.code === "USE_REGULAR_TRANSIT") return "regular-transit";
  return `action-card-${card.code}`;
}

function isShuttleReasonCard(card: Card): boolean {
  return card.code === "USE_REGULAR_TRANSIT" || card.code === "SHUTTLE_CANDIDATE";
}

function openCardEvidence(card: Card) {
  store.openEvidenceByCard(card.id, card.claim_ids[0]);
}

async function exportPortablePng() {
  if (!portableCardRef.value) return;
  exportingPng.value = true;
  exportNotice.value = null;
  try {
    const dataUrl = await domToPng(portableCardRef.value, {
      scale: 2,
      backgroundColor: "#0b1220",
    });
    const link = document.createElement("a");
    link.download = `赴面南京-${store.eventDate}.png`;
    link.href = dataUrl;
    link.click();
    exportNotice.value = "已导出深空毛玻璃高清 PNG 随身赴面卡，可直接保存至手机相册！";
    window.setTimeout(() => (exportNotice.value = null), 3500);
  } catch {
    exportNotice.value = "导出 PNG 时遇到浏览器限制，请使用「推送 / 复制文案」按钮。";
  } finally {
    exportingPng.value = false;
  }
}

const dimensionMeta = [
  { key: "stay" as const, title: "住 · 住宿与驿站", icon: BedDouble },
  { key: "travel" as const, title: "行 · 交通与接驳", icon: TrainFront },
  { key: "wear" as const, title: "穿 · 天气与物资", icon: Shirt },
  { key: "avoid" as const, title: "避 · 风险与避坑", icon: ShieldAlert },
];
</script>

<template>
  <div class="space-y-5">
    <!-- 顶部零 LLM 即时重算条（当独立挂载时展示） -->
    <QuickRecalcBar v-if="!hideRecalcBar" />

    <!-- 未生成计划提示 -->
    <div
      v-if="!store.cards"
      class="glass-panel rounded-3xl p-10 text-center"
    >
      <p class="text-sm text-slate-300">还没有生成个人赴面卡，请先回到首页说一句你的来宁安排。</p>
      <button
        type="button"
        class="btn-aurora mt-3 rounded-xl px-4 py-2 text-xs font-semibold cursor-pointer"
        @click="store.backToLanding()"
      >
        前往对话首页
      </button>
    </div>

    <template v-else>
      <!-- 阶段过滤 + 导出与推送工具栏 -->
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div class="flex flex-wrap gap-1.5">
          <button
            type="button"
            class="rounded-full px-3.5 py-1.5 text-xs font-semibold transition cursor-pointer"
            :class="
              selectedStage === 'all'
                ? 'bg-sky-500 text-white shadow-sm'
                : 'border border-white/15 bg-white/5 text-slate-300 hover:bg-white/10'
            "
            @click="selectedStage = 'all'"
          >
            全部三阶段
          </button>
          <button
            v-for="s in stages"
            :key="s.key"
            type="button"
            class="rounded-full px-3.5 py-1.5 text-xs font-semibold transition cursor-pointer"
            :class="
              selectedStage === s.key
                ? 'bg-sky-500 text-white shadow-sm'
                : 'border border-white/15 bg-white/5 text-slate-300 hover:bg-white/10'
            "
            @click="selectedStage = s.key"
          >
            {{ s.label }}
          </button>
        </div>

        <div class="flex flex-wrap items-center gap-2">
          <button
            data-testid="export-png-btn"
            type="button"
            :disabled="exportingPng"
            class="btn-glass inline-flex items-center gap-1.5 rounded-xl px-3.5 py-1.5 text-xs font-semibold disabled:opacity-60 cursor-pointer"
            @click="exportPortablePng()"
          >
            <Loader2 v-if="exportingPng" class="h-3.5 w-3.5 animate-spin" />
            <Download v-else class="h-3.5 w-3.5 text-sky-400" />
            {{ exportingPng ? "生成高清长图…" : "导出高清 PNG 长图" }}
          </button>
          <button
            data-testid="open-push-modal"
            type="button"
            class="btn-aurora inline-flex items-center gap-1.5 rounded-xl px-3.5 py-1.5 text-xs font-semibold cursor-pointer"
            @click="store.showPushModal = true"
          >
            <Share2 class="h-3.5 w-3.5" />
            推送飞书 / 企微 / 日历
          </button>
        </div>
      </div>

      <div
        v-if="exportNotice"
        class="rounded-2xl border border-emerald-400/35 bg-emerald-500/15 px-4 py-2 text-xs font-medium text-emerald-200"
      >
        {{ exportNotice }}
      </div>

      <!-- 可导出 PNG 的深空毛玻璃随身赴面卡主体 -->
      <div
        ref="portableCardRef"
        data-testid="portable-fumian-card"
        class="glass-panel space-y-5 rounded-3xl p-5"
      >
        <!-- 随身卡封面头 -->
        <div class="relative overflow-hidden rounded-2xl border border-white/15 bg-gradient-to-r from-[#0f172a] via-[#0f1f38] to-[#0d2438]">
          <div class="flex flex-col justify-between gap-4 p-4 sm:flex-row sm:items-center">
            <div class="flex items-center gap-3.5">
              <img
                src="/images/hero-nanjing-yunmicheng.jpg"
                alt="云密城"
                class="h-14 w-24 shrink-0 rounded-xl object-cover ring-1 ring-white/20"
              />
              <div>
                <div class="flex flex-wrap items-center gap-2">
                  <span class="rounded-md bg-gradient-to-r from-sky-500 to-teal-500 px-2 py-0.5 text-[10px] font-bold text-white">
                    赴面 · 南京 随身卡
                  </span>
                  <span class="rounded-md border border-sky-400/30 bg-sky-500/15 px-2 py-0.5 text-[10px] font-semibold text-sky-200">
                    {{ store.purpose === "interview" ? "面试 / 考试" : PURPOSE_LABEL[store.purpose] }} · 软件谷云密城
                  </span>
                </div>
                <h2 class="mt-1 text-base font-bold text-white tabular-nums">
                  {{ store.eventDate }} {{ store.eventTime }} · 从 {{ store.arrivalHub }} 出发
                </h2>
                <p class="text-[11px] text-slate-400 tabular-nums">
                  规则库 {{ store.rulesetVersion }} · 版本 v{{ store.revision }} · 弹性阶段规划（无死板分钟表）
                </p>
              </div>
            </div>

            <div
              v-if="store.weatherSnapshot && store.weatherSnapshot.temperature_2m !== null"
              class="flex items-center gap-2.5 rounded-2xl border border-white/15 bg-white/5 px-3.5 py-2 text-xs tabular-nums"
            >
              <CloudSun class="h-4 w-4 text-amber-300" />
              <div>
                <div class="font-bold text-white">
                  南京 {{ store.weatherSnapshot.temperature_2m }}°C · {{ store.weatherSnapshot.description ?? "" }}
                </div>
                <div class="text-[10px] text-slate-400">
                  体感 {{ store.weatherSnapshot.apparent_temperature ?? "—" }}°C · 降水 {{ store.weatherSnapshot.precipitation_probability ?? "—" }}%
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- 三阶段 × 四维行动卡 -->
        <section
          v-for="stage in visibleStages"
          :key="stage.key"
          :data-testid="`stage-${stage.key}`"
          class="space-y-3"
        >
          <h3 class="flex items-center gap-2 text-sm font-bold text-sky-300">
            <span class="h-2.5 w-2.5 rounded-full bg-gradient-to-r from-sky-400 to-teal-400 shadow-sm shadow-sky-400/50" />
            {{ stage.label }}
          </h3>

          <div class="grid gap-4 md:grid-cols-2">
            <div
              v-for="dim in dimensionMeta"
              :key="dim.key"
              class="glass-inset rounded-2xl p-4"
            >
              <div class="mb-3 flex items-center gap-2 border-b border-white/10 pb-2">
                <component :is="dim.icon" class="h-4 w-4 text-teal-400" />
                <h4 class="text-sm font-bold text-white">{{ dim.title }}</h4>
              </div>

              <div
                v-if="stage.data[dim.key].length === 0"
                class="py-3 text-xs text-slate-500"
              >
                该阶段暂无需要特别处理的事项。
              </div>

              <div v-else class="space-y-3">
                <article
                  v-for="card in stage.data[dim.key]"
                  :key="card.id"
                  :data-testid="cardTestId(card)"
                  class="rounded-xl border border-white/10 bg-[#0b1220]/75 p-3.5 transition hover:border-sky-400/35"
                >
                  <div class="flex items-start justify-between gap-2">
                    <h5 class="text-sm font-semibold text-white">{{ card.title }}</h5>
                    <StatusBadge v-if="card.light" :light="card.light" />
                  </div>

                  <p
                    class="mt-1.5 text-xs leading-5 text-slate-300"
                    :data-testid="isShuttleReasonCard(card) ? 'shuttle-reason' : undefined"
                  >
                    {{ card.detail }}
                  </p>

                  <p
                    v-if="card.action && card.action !== card.detail"
                    class="mt-1.5 text-xs font-medium text-teal-300"
                  >
                    行动：{{ card.action }}
                  </p>

                  <div
                    v-if="card.evidence.length > 0 || card.claim_ids.length > 0"
                    class="mt-2.5 flex items-center justify-between border-t border-white/10 pt-2"
                  >
                    <span class="text-[11px] text-slate-400">
                      依据：{{ card.evidence.join(" / ") || "关联核验断言" }}
                    </span>
                    <button
                      type="button"
                      class="inline-flex items-center gap-1 text-xs font-semibold text-sky-300 hover:text-sky-200 hover:underline cursor-pointer"
                      @click="openCardEvidence(card)"
                    >
                      <FileSearch class="h-3.5 w-3.5" />
                      证据详情
                    </button>
                  </div>
                </article>
              </div>
            </div>
          </div>
        </section>
      </div>

      <!-- 面后 10 秒闭环评判卡片 -->
      <PostInterviewRating />
    </template>
  </div>
</template>
