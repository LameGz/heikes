<script setup lang="ts">
import { ref } from "vue";
import { ThumbsUp, ThumbsDown, CheckCircle2, AlertCircle, Sparkles } from "lucide-vue-next";
import { apiClient, ApiClientError } from "../api/client";

const targetType = ref<"post" | "shuttle" | "food" | "lodging">("post");
const vote = ref<"helpful" | "outdated_or_pitfall" | null>(null);
const comment = ref("");
const consent = ref(true);
const submitting = ref(false);
const resultMsg = ref<string | null>(null);
const errorMsg = ref<string | null>(null);

const targets = [
  { id: "post" as const, label: "社区经验帖核验" },
  { id: "shuttle" as const, label: "软件谷接驳专线" },
  { id: "food" as const, label: "周边实惠吃喝" },
  { id: "lodging" as const, label: "住宿与驿站建议" },
];

async function submitRating(chosenVote: "helpful" | "outdated_or_pitfall") {
  vote.value = chosenVote;
  resultMsg.value = null;
  errorMsg.value = null;
  submitting.value = true;
  try {
    const res = await apiClient.rateExperience({
      venue: "yunmicheng",
      target_type: targetType.value,
      target_id: `yunmicheng_${targetType.value}`,
      vote: chosenVote,
      comment: comment.value.trim() || null,
      consent: consent.value,
    });
    resultMsg.value = res.message;
    comment.value = "";
  } catch (e) {
    errorMsg.value =
      e instanceof ApiClientError ? e.message : "提交评判失败，请稍后重试。";
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <section
    data-testid="post-interview-rating"
    class="glass-panel rounded-3xl p-5"
  >
    <div class="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-3">
      <div class="flex items-center gap-2.5">
        <span class="flex h-8 w-8 items-center justify-center rounded-xl bg-teal-500/20 text-teal-300">
          <Sparkles class="h-4 w-4" />
        </span>
        <div>
          <h3 class="text-sm font-bold text-white">
            面完试 / 考完试 / 办完事啦？花 10 秒帮下一位来南京的人评判一下
          </h3>
          <p class="text-[11px] text-slate-400">
            你的真实反馈经本地 PII 脱敏进入待审队列，核验后将直接优化下一次经验鉴别
          </p>
        </div>
      </div>

      <div class="flex flex-wrap gap-1.5">
        <button
          v-for="t in targets"
          :key="t.id"
          type="button"
          class="rounded-full px-3 py-1 text-xs font-medium transition cursor-pointer"
          :class="
            targetType === t.id
              ? 'bg-sky-500 text-white shadow-sm'
              : 'border border-white/10 bg-white/5 text-slate-300 hover:bg-white/10'
          "
          @click="targetType = t.id"
        >
          {{ t.label }}
        </button>
      </div>
    </div>

    <div class="mt-3.5 flex flex-col gap-3 sm:flex-row sm:items-center">
      <input
        data-testid="rating-comment"
        v-model="comment"
        type="text"
        maxlength="240"
        placeholder="可选补充一句实感（如：今天云密城食堂出餐很快 / 接驳车8点准时发车，请勿留手机号）"
        class="glass-input flex-1 rounded-xl px-3.5 py-2 text-xs"
      />

      <div class="flex shrink-0 gap-2">
        <button
          data-testid="rate-helpful"
          type="button"
          :disabled="submitting"
          class="inline-flex items-center gap-1.5 rounded-xl border border-emerald-400/35 bg-emerald-500/15 px-3.5 py-2 text-xs font-semibold text-emerald-200 hover:bg-emerald-500/25 disabled:opacity-60 cursor-pointer"
          @click="submitRating('helpful')"
        >
          <ThumbsUp class="h-3.5 w-3.5" />
          亲测靠谱
        </button>
        <button
          data-testid="rate-pitfall"
          type="button"
          :disabled="submitting"
          class="inline-flex items-center gap-1.5 rounded-xl border border-rose-400/35 bg-rose-500/15 px-3.5 py-2 text-xs font-semibold text-rose-200 hover:bg-rose-500/25 disabled:opacity-60 cursor-pointer"
          @click="submitRating('outdated_or_pitfall')"
        >
          <ThumbsDown class="h-3.5 w-3.5" />
          已过期 / 踩雷
        </button>
      </div>
    </div>

    <div
      v-if="resultMsg"
      data-testid="rating-success"
      class="mt-3 flex items-center gap-2 rounded-xl border border-emerald-400/35 bg-emerald-500/15 px-3 py-2 text-xs font-medium text-emerald-200"
    >
      <CheckCircle2 class="h-4 w-4 shrink-0 text-emerald-300" />
      <span>{{ resultMsg }}</span>
    </div>

    <div
      v-if="errorMsg"
      data-testid="rating-error"
      class="mt-3 flex items-center gap-2 rounded-xl border border-rose-400/35 bg-rose-500/15 px-3 py-2 text-xs text-rose-200"
    >
      <AlertCircle class="h-4 w-4 shrink-0 text-rose-300" />
      <span>{{ errorMsg }}</span>
    </div>
  </section>
</template>
