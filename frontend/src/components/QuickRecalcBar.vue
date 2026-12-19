<script setup lang="ts">
import { RefreshCw, Zap, AlertCircle } from "lucide-vue-next";
import { usePlanStore } from "../stores/usePlanStore";
import type { Purpose } from "../types/api";
import { PURPOSE_LABEL } from "../utils/labels";

const store = usePlanStore();

function onDateChange(val: string) {
  store.eventDate = val;
  store.enforceBoardingClamp();
}

function onPurposeChange(val: Purpose) {
  store.purpose = val;
  if (val !== "interview" && store.eligibility.work === "job_search") {
    store.eligibility.work = "none";
  } else if (val === "interview" && store.eligibility.work === "none") {
    store.eligibility.work = "job_search";
  }
}
</script>

<template>
  <div class="glass-panel rounded-2xl p-3.5">
    <div class="flex flex-wrap items-end justify-between gap-3">
      <div class="flex flex-wrap items-end gap-3">
        <div>
          <label class="mb-1 block text-[11px] font-medium text-slate-400">
            活动 / 面试 / 考试日期
          </label>
          <input
            data-testid="event-date"
            type="date"
            :value="store.eventDate"
            class="glass-input rounded-xl px-2.5 py-1.5 text-xs sm:text-sm tabular-nums"
            @input="onDateChange(($event.target as HTMLInputElement).value)"
          />
        </div>

        <div>
          <label class="mb-1 block text-[11px] font-medium text-slate-400">
            计划乘接驳时间
          </label>
          <input
            data-testid="boarding-time"
            type="time"
            v-model="store.boardingTime"
            class="glass-input rounded-xl px-2.5 py-1.5 text-xs sm:text-sm tabular-nums"
          />
        </div>

        <div>
          <label class="mb-1 block text-[11px] font-medium text-slate-400">
            来宁目的
          </label>
          <select
            data-testid="quick-purpose"
            :value="store.purpose"
            class="glass-input rounded-xl px-2.5 py-1.5 text-xs sm:text-sm"
            @change="onPurposeChange(($event.target as HTMLSelectElement).value as Purpose)"
          >
            <option
              v-for="(label, key) in PURPOSE_LABEL"
              :key="key"
              :value="key"
            >
              {{ key === "interview" ? "面试 / 考试" : label }}
            </option>
          </select>
        </div>

        <button
          data-testid="recalculate"
          type="button"
          :disabled="store.recalculating"
          class="btn-aurora inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs sm:text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-60 cursor-pointer"
          @click="store.triggerRecalculate()"
        >
          <RefreshCw
            class="h-4 w-4"
            :class="{ 'animate-spin': store.recalculating }"
          />
          {{ store.recalculating ? "重算中…" : "零 LLM 即时重算" }}
        </button>
      </div>

      <div
        v-if="store.lastLlmReused || store.lastRecalcMs !== null"
        data-testid="recalc-metrics"
        class="inline-flex items-center gap-1.5 rounded-full border border-teal-400/30 bg-teal-500/15 px-3 py-1 text-xs font-medium text-teal-200 tabular-nums"
      >
        <Zap class="h-3.5 w-3.5 text-teal-300" />
        <span>
          确定性引擎即时重算 · LLM 调用 {{ store.lastExtractionInvocations }} 次
          <template v-if="store.lastRecalcMs !== null">
            · 耗时 {{ store.lastRecalcMs }} ms
          </template>
          · v{{ store.revision }}
        </span>
      </div>
    </div>

    <div
      v-if="store.timelineClampNotice"
      data-testid="timeline-clamp-notice"
      class="mt-2.5 flex items-center gap-2 rounded-xl border border-amber-400/30 bg-amber-500/15 px-3 py-1.5 text-xs text-amber-200"
    >
      <AlertCircle class="h-3.5 w-3.5 shrink-0 text-amber-300" />
      <span>{{ store.timelineClampNotice }}</span>
    </div>

    <div
      v-if="store.sessionRecoveryNotice"
      data-testid="session-recovery-notice"
      class="mt-2.5 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-rose-400/35 bg-rose-500/15 px-3 py-2 text-xs text-rose-200"
    >
      <span>{{ store.sessionRecoveryNotice }}</span>
      <button
        data-testid="session-reverify"
        type="button"
        class="rounded-lg bg-rose-600 px-2.5 py-1 font-medium text-white hover:bg-rose-500 cursor-pointer"
        @click="store.submitVerifyAndBuild()"
      >
        重新核验生成赴面卡
      </button>
    </div>
  </div>
</template>
