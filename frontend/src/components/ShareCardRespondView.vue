<script setup lang="ts">
import { onMounted, ref } from "vue";
import { CheckCircle2, AlertCircle, RefreshCw } from "lucide-vue-next";
import { apiClient, ApiClientError } from "../api/client";
import type { ShareCardPublicView } from "../types/api";

const props = defineProps<{ shareId: string }>();

const card = ref<ShareCardPublicView | null>(null);
const loading = ref(true);
const submitting = ref(false);
const error = ref<string | null>(null);
const answered = ref(false);

async function load() {
  loading.value = true;
  error.value = null;
  try {
    card.value = await apiClient.getShareCard(props.shareId);
  } catch (e) {
    error.value = e instanceof ApiClientError ? e.message : "求证卡不存在或已过期。";
  } finally {
    loading.value = false;
  }
}

async function submitAnswer(obsValue: string) {
  if (submitting.value || !card.value) return;
  submitting.value = true;
  error.value = null;
  try {
    const receipt = await apiClient.respondShareCard(props.shareId, { obs_value: obsValue });
    card.value = { ...card.value, pulse: receipt.pulse };
    answered.value = true;
  } catch (e) {
    error.value = e instanceof ApiClientError ? e.message : "提交失败，请稍后重试。";
  } finally {
    submitting.value = false;
  }
}

function goHome() {
  window.location.href = "/";
}

onMounted(() => {
  void load();
});
</script>

<template>
  <div class="flex min-h-screen items-center justify-center bg-[#F6F4EF] px-5 py-12 text-[#161614]">
    <div
      data-testid="public-share-card-view"
      class="w-full max-w-lg space-y-6 rounded-3xl border border-[#E4DFD4] bg-white p-7 shadow-[0_20px_50px_rgba(22,22,20,0.08)]"
    >
      <div class="flex items-center justify-between">
        <span class="text-xs font-semibold tracking-wider text-[#194A3E] uppercase">
          赴面 · 现场 1 秒互助求证卡
        </span>
        <button
          type="button"
          class="inline-flex items-center gap-1 text-xs text-[#888278] hover:text-[#194A3E] cursor-pointer"
          @click="load()"
        >
          <RefreshCw class="h-3.5 w-3.5" />
          刷新
        </button>
      </div>

      <div v-if="loading" class="py-8 text-center text-sm text-[#888278]">
        正在加载求证卡…
      </div>

      <div v-else-if="error && !card" class="flex items-center gap-2 text-sm text-[#B63A35]">
        <AlertCircle class="h-4 w-4 shrink-0" />
        <span>{{ error }}</span>
      </div>

      <template v-else-if="card">
        <div class="space-y-2">
          <h1 class="font-editorial text-2xl font-semibold leading-snug text-[#161614]">
            {{ card.question_text }}
          </h1>
          <p class="text-xs text-[#888278]">
            本卡片已做隐私隔离，不含提问者的姓名、公司或个人行程；你的匿名 1 秒反馈将实时帮助后来人。
          </p>
        </div>

        <div class="grid gap-2.5 sm:grid-cols-2">
          <button
            v-for="opt in card.answer_options"
            :key="opt.value"
            :data-testid="`share-opt-${opt.value}`"
            type="button"
            :disabled="submitting || card.status !== 'open'"
            class="rounded-2xl border border-[#D8D2C5] bg-[#F6F4EF] px-4 py-3 text-left text-sm font-medium text-[#161614] transition hover:border-[#194A3E] hover:bg-[#E9F1EE] disabled:opacity-50 cursor-pointer"
            @click="submitAnswer(opt.value)"
          >
            {{ opt.label }}
          </button>
        </div>

        <div v-if="answered" class="flex items-center gap-2 rounded-xl bg-[#E9F1EE] px-4 py-2.5 text-xs text-[#1D6A4A]">
          <CheckCircle2 class="h-4 w-4 shrink-0" />
          <span>感谢互助！你的现场实测已即时更新给提问者与同场伙伴。</span>
        </div>

        <div v-if="error" class="text-xs text-[#B63A35]">{{ error }}</div>

        <div class="rounded-2xl border border-[#EAE5DA] bg-[#FDFCF9] p-4 text-xs leading-6 text-[#534F49]">
          <div class="font-semibold text-[#161614]">
            当前实况聚合：{{ card.pulse.status.toUpperCase() }}（有效观察 {{ card.pulse.total_valid }} 条）
          </div>
          <p class="mt-1">{{ card.pulse.summary_text }}</p>
        </div>

        <div class="border-t border-[#EAE5DA] pt-4 text-right">
          <button
            type="button"
            class="text-xs font-medium text-[#194A3E] hover:underline cursor-pointer"
            @click="goHome()"
          >
            我也去核验帖子 / 查攻略 →
          </button>
        </div>
      </template>
    </div>
  </div>
</template>
