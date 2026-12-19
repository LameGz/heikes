<script setup lang="ts">
import { computed } from "vue";
import { X, ExternalLink, Scale, CalendarClock } from "lucide-vue-next";
import { usePlanStore } from "../stores/usePlanStore";
import StatusBadge from "./StatusBadge.vue";
import {
  AD_LABEL,
  FACT_LABEL,
  FIT_LABEL,
  KIND_LABEL,
  formatReason,
} from "../utils/labels";

const store = usePlanStore();

const isOpen = computed(
  () => Boolean(store.activeDrawerClaimId || store.activeDrawerCardId)
);

const activePair = computed(() => {
  if (!store.activeDrawerClaimId) return null;
  return (
    store.claimPairs.find((p) => p.claimId === store.activeDrawerClaimId) ?? null
  );
});

const activeCard = computed(() => {
  if (!store.activeDrawerCardId || !store.cards) return null;
  const all = [
    ...store.cards.before_departure.stay,
    ...store.cards.before_departure.travel,
    ...store.cards.before_departure.wear,
    ...store.cards.before_departure.avoid,
    ...store.cards.on_arrival.stay,
    ...store.cards.on_arrival.travel,
    ...store.cards.on_arrival.wear,
    ...store.cards.on_arrival.avoid,
    ...store.cards.interview_day.stay,
    ...store.cards.interview_day.travel,
    ...store.cards.interview_day.wear,
    ...store.cards.interview_day.avoid,
  ];
  return all.find((c) => c.id === store.activeDrawerCardId) ?? null;
});

const evidenceIds = computed(() => {
  const set = new Set<string>();
  for (const id of activePair.value?.verdict?.evidence ?? []) set.add(id);
  for (const id of activeCard.value?.evidence ?? []) set.add(id);
  return Array.from(set);
});

const resolvedSources = computed(() => {
  const dict = store.catalog?.sources ?? {};
  return evidenceIds.value.map((id) => ({
    id,
    source: dict[id] ?? null,
  }));
});

const showHousingQuotaBreakdown = computed(() => {
  return (
    activePair.value?.claim.kind === "housing_policy" ||
    evidenceIds.value.includes("N")
  );
});

const showSubsidyTimeline = computed(() => {
  return (
    activePair.value?.claim.kind === "subsidy_policy" ||
    (evidenceIds.value.includes("OLD") && evidenceIds.value.includes("E"))
  );
});
</script>

<template>
  <Teleport to="body">
    <div
      v-if="isOpen"
      class="fixed inset-0 z-50 flex justify-end bg-[#161614]/30 backdrop-blur-[2px]"
      @click.self="store.closeEvidenceDrawer()"
    >
      <aside
        data-testid="evidence-drawer"
        class="flex h-full w-full max-w-[460px] flex-col border-l border-[#E4DFD4] bg-[#F6F4EF] text-[#161614] shadow-2xl"
      >
        <div class="flex items-center justify-between border-b border-[#E4DFD4] px-6 py-5">
          <div>
            <h2 class="font-editorial text-lg font-semibold text-[#161614]">官方核验依据</h2>
            <p class="font-mono-num text-[11px] text-[#888278]">
              规则库 {{ store.rulesetVersion }}
            </p>
          </div>
          <button
            data-testid="close-drawer"
            type="button"
            class="rounded-full p-1.5 text-[#534F49] hover:bg-[#EFECE4] cursor-pointer"
            @click="store.closeEvidenceDrawer()"
          >
            <X class="h-5 w-5" />
          </button>
        </div>

        <div class="flex-1 space-y-6 overflow-y-auto px-6 py-5 text-sm">
          <section v-if="activePair" class="space-y-2 border-b border-[#E4DFD4] pb-5">
            <div class="flex items-center justify-between">
              <span class="text-xs font-medium text-[#194A3E]">
                {{ KIND_LABEL[activePair.claim.kind] }}
              </span>
              <StatusBadge v-if="activePair.verdict" :light="activePair.verdict.light" />
            </div>
            <blockquote class="border-l-2 border-[#194A3E] pl-3.5 text-[15px] font-semibold text-[#161614]">
              “{{ activePair.claim.quote }}”
            </blockquote>
            <div v-if="activePair.verdict" class="flex flex-wrap gap-3 pt-1 text-xs text-[#534F49]">
              <span>事实：{{ FACT_LABEL[activePair.verdict.fact] }}</span>
              <span>·</span>
              <span>对你：{{ FIT_LABEL[activePair.verdict.fit] }}</span>
              <span v-if="activePair.verdict.ad !== 'none'" class="font-semibold text-[#B63A35]">
                · {{ AD_LABEL[activePair.verdict.ad] }}
              </span>
            </div>
          </section>

          <section v-else-if="activeCard" class="space-y-1.5 border-b border-[#E4DFD4] pb-5">
            <div class="flex items-center justify-between">
              <h3 class="font-semibold text-[#161614]">{{ activeCard.title }}</h3>
              <StatusBadge v-if="activeCard.light" :light="activeCard.light" />
            </div>
            <p class="text-xs leading-6 text-[#534F49]">{{ activeCard.detail }}</p>
          </section>

          <section v-if="activePair?.verdict" class="space-y-2">
            <h3 class="text-xs font-semibold tracking-wider text-[#888278] uppercase">判定原因</h3>
            <ul class="space-y-1.5 text-xs leading-6 text-[#35332F]">
              <li v-for="r in activePair.verdict.reasons" :key="r">· {{ formatReason(r) }}</li>
            </ul>
          </section>

          <section
            v-if="showHousingQuotaBreakdown"
            data-testid="drawer-housing-breakdown"
            class="rounded-2xl border border-[#E4DFD4] bg-white p-4 text-xs leading-6 text-[#35332F]"
          >
            <div class="mb-1.5 flex items-center gap-1.5 font-semibold text-[#194A3E]">
              <Scale class="h-4 w-4" />
              宁青驿站跨站折算上限
            </div>
            <p>一类单次 ≤5 天 / 年 ≤15 天（1天折算二类2天）；二类单次 ≤10 天 / 年 ≤30 天；全年累计申请 ≤3 次、折算合计 ≤30 单位。</p>
          </section>

          <section
            v-if="showSubsidyTimeline"
            data-testid="drawer-subsidy-timeline"
            class="rounded-2xl border border-[#B63A35]/25 bg-[#FAF0EF] p-4 text-xs leading-6 text-[#534F49]"
          >
            <div class="mb-1.5 flex items-center gap-1.5 font-semibold text-[#B63A35]">
              <CalendarClock class="h-4 w-4" />
              原 1000 元一次性面试补贴已停止
            </div>
            <p>2024-12-27 南京市人社局公告整合相关政策，自 2025-01-01 起停止原面试补贴。</p>
          </section>

          <section class="space-y-2.5">
            <h3 class="text-xs font-semibold tracking-wider text-[#888278] uppercase">官方出处</h3>
            <div v-if="resolvedSources.length === 0" class="text-xs text-[#888278]">
              该项为主观经验或信息不足项，无对应官方政策文件。
            </div>
            <div
              v-for="item in resolvedSources"
              :key="item.id"
              class="flex items-start justify-between gap-3 border-b border-[#E4DFD4] pb-3 text-xs last:border-b-0"
            >
              <div>
                <div class="font-medium text-[#161614]">
                  {{ item.source?.title ?? `依据 ${item.id}` }}
                </div>
                <div class="font-mono-num mt-0.5 text-[11px] text-[#888278]">
                  发布：{{ item.source?.published_on ?? "—" }}
                </div>
              </div>
              <a
                v-if="item.source?.url"
                :href="item.source.url"
                target="_blank"
                rel="noopener noreferrer"
                class="inline-flex shrink-0 items-center gap-1 font-medium text-[#194A3E] hover:underline"
              >
                原文
                <ExternalLink class="h-3 w-3" />
              </a>
            </div>
          </section>

          <section
            v-if="activePair?.verdict?.action || activeCard?.action"
            class="rounded-2xl bg-[#194A3E] p-4 text-[#F6F4EF]"
          >
            <div class="text-[11px] tracking-wider text-[#F6F4EF]/70 uppercase">建议行动</div>
            <p class="mt-1 text-xs leading-6">
              {{ activePair?.verdict?.action ?? activeCard?.action }}
            </p>
          </section>
        </div>
      </aside>
    </div>
  </Teleport>
</template>
