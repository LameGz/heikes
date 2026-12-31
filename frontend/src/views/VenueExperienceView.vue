<script setup lang="ts">
import { onMounted, ref } from "vue";
import {
  Send,
  AlertCircle,
  CheckCircle2,
  ThumbsUp,
  ThumbsDown,
  Plus,
  X,
} from "lucide-vue-next";
import { usePlanStore } from "../stores/usePlanStore";
import { apiClient, ApiClientError } from "../api/client";
import type { Venue } from "../types/api";

const store = usePlanStore();

const ratingTarget = ref<"post" | "shuttle" | "food" | "lodging">("shuttle");
const ratingComment = ref("");
const ratingSubmitting = ref(false);
const ratingSuccess = ref<string | null>(null);
const ratingError = ref<string | null>(null);

const showSubmitForm = ref(false);
const expVenue = ref<Venue>("yunmicheng");
const expDate = ref("2026-12-19");
const expText = ref("");
const expConsent = ref(false);
const expSubmitting = ref(false);
const expError = ref<string | null>(null);
const expSuccess = ref<string | null>(null);

const venueNames: Record<Venue, string> = {
  yunmicheng: "软件谷 · 云密城",
  nanjing_south: "南京南站",
  tianlongsi: "天隆寺地铁站",
};

const ratingTargets = [
  { id: "shuttle" as const, label: "接驳专线" },
  { id: "post" as const, label: "经验核验" },
  { id: "food" as const, label: "周边餐饮" },
  { id: "lodging" as const, label: "住宿建议" },
];

const pulseSpot = ref<"east_gate" | "west_gate" | "south_gate" | "north_gate" | "tianlongsi_exit3" | "canteen">("east_gate");
const pulseNotice = ref<string | null>(null);
const shareNotice = ref<string | null>(null);
const shareUrl = ref<string | null>(null);
const copyNotice = ref<string | null>(null);

const gatePulseOptions = [
  { value: "walk_in", label: "可直接进入" },
  { value: "reservation_required", label: "需要提前预约" },
  { value: "closed", label: "入口关闭 / 不可进" },
];

async function sendGatePulse(obsValue: string) {
  pulseNotice.value = null;
  const ok = await store.submitQuickPulse(pulseSpot.value, "gate_access", obsValue);
  pulseNotice.value = ok ? "已记录 1 条结构化现场实测（同时间窗防重计票）。" : "提交实测失败，请稍后重试。";
}

async function createGroupShareCard() {
  shareNotice.value = null;
  copyNotice.value = null;
  const card = await store.generateShareCard("gate_access", pulseSpot.value);
  if (card) {
    shareUrl.value = `${window.location.origin}/?share=${encodeURIComponent(card.share_id)}`;
    shareNotice.value = `已生成隐私隔离求证卡（编号 ${card.share_id}），不含你的个人行程或身份，发到面试/活动群即可让刚去过的人 1 秒点答。`;
  } else {
    shareNotice.value = "生成求证卡失败，请确认后端服务已运行。";
  }
}

async function copyShareLink() {
  if (!shareUrl.value) return;
  try {
    await navigator.clipboard.writeText(shareUrl.value);
    copyNotice.value = "已复制求证短链，可直接粘贴到微信/牛客群！";
  } catch {
    copyNotice.value = "请手动复制上方链接。";
  }
}

async function refreshActiveShare() {
  if (!store.activeShareCard) return;
  await store.refreshShareCard(store.activeShareCard.share_id);
}

onMounted(() => {
  void store.loadVenueAndExperiences();
  void store.loadVenuePulse("yunmicheng", pulseSpot.value, "gate_access");
});

async function submitQuickRating(vote: "helpful" | "outdated_or_pitfall") {
  ratingSuccess.value = null;
  ratingError.value = null;
  ratingSubmitting.value = true;
  try {
    const res = await apiClient.rateExperience({
      venue: "yunmicheng",
      target_type: ratingTarget.value,
      target_id: `yunmicheng_${ratingTarget.value}`,
      vote,
      comment: ratingComment.value.trim() || null,
      consent: true,
      episode_id: store.currentEpisodeId,
    });
    ratingSuccess.value = ratingComment.value.trim()
      ? `${res.message} 你的真实亲历心得已同步沉淀进个人长期记忆，下次同类行程将自动为你复用！`
      : res.message;
    ratingComment.value = "";
    void store.loadTimelineSummary(12);
  } catch (e) {
    ratingError.value =
      e instanceof ApiClientError ? e.message : "提交评价失败，请稍后重试。";
  } finally {
    ratingSubmitting.value = false;
  }
}

async function submitFieldExperience() {
  expError.value = null;
  expSuccess.value = null;
  if (expText.value.trim().length < 5) {
    expError.value = "请至少填写 5 个字的有效现场观察。";
    return;
  }
  if (!expConsent.value) {
    expError.value = "请先勾选脱敏处理与审核授权。";
    return;
  }
  expSubmitting.value = true;
  try {
    const res = await apiClient.submitExperience({
      venue: expVenue.value,
      observed_on: expDate.value,
      text: expText.value.trim(),
      consent: true,
    });
    expSuccess.value =
      res.message ?? `已提交（回执 ${res.submission_id}），核验通过后将展示给下一位赴面者。`;
    expText.value = "";
    expConsent.value = false;
    await store.loadVenueAndExperiences();
  } catch (e) {
    expError.value =
      e instanceof ApiClientError ? e.message : "提交失败，请稍后重试。";
  } finally {
    expSubmitting.value = false;
  }
}
</script>

<template>
  <div class="space-y-12">
    <!-- ========== 画廊式云密城实景 + 南京南站首站清单 ========== -->
    <section class="grid gap-10 border-b border-[#E4DFD4] pb-10 lg:grid-cols-12">
      <div class="space-y-4 lg:col-span-7">
        <div>
          <div class="text-xs font-medium tracking-[0.12em] text-[#194A3E] uppercase">
            Field Scenes
          </div>
          <h2 class="font-editorial mt-1 text-2xl font-semibold text-[#161614]">
            南京软件谷 · 云密城现场
          </h2>
        </div>

        <div
          v-if="store.venueScenes && store.venueScenes.scenes.length > 0"
          class="grid gap-5 sm:grid-cols-2"
        >
          <figure v-for="scene in store.venueScenes.scenes" :key="scene.id">
            <img
              :src="scene.asset_path"
              :alt="scene.spot"
              class="h-48 w-full rounded-[18px] object-cover"
            />
            <figcaption class="mt-2.5 text-xs">
              <div class="font-semibold text-[#161614]">{{ scene.spot }}</div>
              <div class="font-mono-num text-[11px] text-[#888278]">
                {{ scene.shot_at.slice(0, 10) }} · {{ scene.credit }}
              </div>
            </figcaption>
          </figure>
        </div>

        <figure v-else data-testid="scenes-empty" class="space-y-2.5">
          <img
            src="/images/hero-nanjing-yunmicheng.jpg"
            alt="云密城园区示意"
            class="h-60 w-full rounded-[20px] object-cover"
          />
          <figcaption class="text-xs leading-5 text-[#534F49]">
            <strong class="text-[#161614]">园区实地提示：</strong>
            首次到访请提前向 HR / 主办方确认具体楼栋，东门与西门步行差约 6 分钟（实地实拍图集持续采集中，严禁用网图冒充）。
          </figcaption>
        </figure>
      </div>

      <div class="flex flex-col justify-between lg:col-span-5 lg:border-l lg:border-[#E4DFD4] lg:pl-10">
        <div class="space-y-4">
          <div class="text-xs font-medium tracking-[0.12em] text-[#888278] uppercase">
            Arrival Hub
          </div>
          <h3 class="font-editorial text-xl font-semibold text-[#161614]">
            {{ store.venueScenes?.south_station.title ?? "南京南站“青年之家”首站服务中心" }}
          </h3>
          <ul class="space-y-3 pt-1 text-sm text-[#35332F]">
            <li
              v-for="item in store.venueScenes?.south_station.items ?? [
                '青年之家首站服务中心',
                '启航南京就业服务站',
                '来宁人才政策导览',
                '智能行李寄存柜（空位及收费现场确认）',
              ]"
              :key="item"
              class="flex items-start gap-2.5"
            >
              <span class="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[#194A3E]" />
              <span>{{ item }}</span>
            </li>
          </ul>
        </div>
        <p class="mt-6 text-[11px] text-[#888278]">
          依据：南京市政府公开报道（证据 S），寄存空位及收费以现场公示为准。
        </p>
      </div>
    </section>

    <!-- ========== MVP v5：场点实况脉搏（Venue Pulse） + 群聊求证卡（隐私隔离） ========== -->
    <section data-testid="venue-pulse-section" class="space-y-4 border-b border-[#E4DFD4] pb-10">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div class="text-xs font-medium tracking-[0.12em] text-[#194A3E] uppercase">
            Venue Pulse & Share Verify
          </div>
          <h3 class="font-editorial mt-0.5 text-lg font-semibold text-[#161614]">
            现场实况脉搏 · 1 秒打卡或发群聊求证卡
          </h3>
          <p class="mt-0.5 text-xs text-[#888278]">
            纯枚举实测按独立来源与时效窗聚合，绝不替代官方公告，出现分歧将显式提示
          </p>
        </div>

        <button
          data-testid="create-share-card-btn"
          type="button"
          class="btn-pine inline-flex items-center gap-1.5 rounded-full px-4 py-2 text-xs font-medium cursor-pointer"
          @click="createGroupShareCard()"
        >
          生成群聊求证卡（脱敏）
        </button>
      </div>

      <div v-if="store.venuePulse" class="rounded-2xl border border-[#E4DFD4] bg-white p-4 text-xs leading-6 text-[#35332F]">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <span class="font-semibold text-[#161614]">
            当前状态：{{ store.venuePulse.status.toUpperCase() }}（有效观察 {{ store.venuePulse.total_valid }} 条 · 独立来源 {{ store.venuePulse.independent_sources }}）
          </span>
          <span class="font-mono-num text-[11px] text-[#888278]">
            时效窗 {{ store.venuePulse.freshness_window_minutes }} 分钟
          </span>
        </div>
        <p class="mt-1.5 text-[#161614]">{{ store.venuePulse.summary_text }}</p>
        <p class="mt-1 text-[11px] text-[#888278]">{{ store.venuePulse.disclaimer }}</p>
      </div>

      <div class="flex flex-wrap items-center gap-2 text-xs">
        <span class="text-[#888278]">我刚到过云密城东门：</span>
        <button
          v-for="opt in gatePulseOptions"
          :key="opt.value"
          :data-testid="`pulse-btn-${opt.value}`"
          type="button"
          class="rounded-full border border-[#D8D2C5] bg-white px-3.5 py-1.5 font-medium text-[#35332F] transition hover:border-[#194A3E] hover:text-[#194A3E] cursor-pointer"
          @click="sendGatePulse(opt.value)"
        >
          {{ opt.label }}
        </button>
      </div>

      <div v-if="pulseNotice" class="text-xs text-[#1D6A4A]">{{ pulseNotice }}</div>
      <div v-if="shareNotice" data-testid="share-card-created" class="space-y-2 rounded-xl border border-[#194A3E]/25 bg-[#E9F1EE]/60 px-4 py-3 text-xs text-[#194A3E]">
        <div>{{ shareNotice }}</div>
        <div v-if="shareUrl" class="flex flex-wrap items-center gap-2 pt-1">
          <code class="rounded bg-white px-2.5 py-1 font-mono-num text-[11px] text-[#161614] border border-[#D8D2C5]">
            {{ shareUrl }}
          </code>
          <button
            type="button"
            class="btn-pine rounded-full px-3 py-1 text-[11px] font-medium cursor-pointer"
            @click="copyShareLink()"
          >
            复制求证链接
          </button>
          <button
            type="button"
            class="btn-stone rounded-full px-3 py-1 text-[11px] font-medium cursor-pointer"
            @click="refreshActiveShare()"
          >
            刷新最新回流
          </button>
        </div>
        <div v-if="copyNotice" class="text-[11px] text-[#1D6A4A]">{{ copyNotice }}</div>
      </div>
    </section>

    <!-- ========== 10 秒面后评判（无框轻量单行） ========== -->
    <section data-testid="post-interview-rating" class="space-y-4 border-b border-[#E4DFD4] pb-10">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 class="font-editorial text-lg font-semibold text-[#161614]">
            办完事啦？花 10 秒帮下一位来南京的人避个坑
          </h3>
          <p class="mt-0.5 text-xs text-[#888278]">
            自动脱敏进入待审队列，核验后将直接校准路线与经验准确度
          </p>
        </div>

        <div class="flex flex-wrap gap-1.5 text-xs">
          <button
            v-for="t in ratingTargets"
            :key="t.id"
            type="button"
            class="rounded-full border px-3 py-1 transition cursor-pointer"
            :class="
              ratingTarget === t.id
                ? 'border-[#194A3E] bg-[#194A3E] text-white'
                : 'border-[#E4DFD4] bg-white text-[#534F49] hover:border-[#194A3E]'
            "
            @click="ratingTarget = t.id"
          >
            {{ t.label }}
          </button>
        </div>
      </div>

      <div class="flex flex-col gap-3 sm:flex-row sm:items-center">
        <input
          data-testid="rating-comment"
          v-model="ratingComment"
          type="text"
          maxlength="240"
          placeholder="顺手留一句实感（如：今天8点接驳车准时发车 / 园区食堂出餐很快，请勿留手机号）"
          class="editorial-input flex-1 rounded-full px-4 py-2.5 text-xs"
        />
        <div class="flex shrink-0 gap-2">
          <button
            data-testid="rate-helpful"
            type="button"
            :disabled="ratingSubmitting"
            class="inline-flex items-center gap-1.5 rounded-full border border-[#1D6A4A]/35 bg-[#E9F1EE] px-4 py-2 text-xs font-medium text-[#1D6A4A] hover:bg-[#dcebe5] disabled:opacity-50 cursor-pointer"
            @click="submitQuickRating('helpful')"
          >
            <ThumbsUp class="h-3.5 w-3.5" />
            亲测靠谱
          </button>
          <button
            data-testid="rate-pitfall"
            type="button"
            :disabled="ratingSubmitting"
            class="inline-flex items-center gap-1.5 rounded-full border border-[#B63A35]/30 bg-[#FAF0EF] px-4 py-2 text-xs font-medium text-[#B63A35] hover:bg-[#f4e2e0] disabled:opacity-50 cursor-pointer"
            @click="submitQuickRating('outdated_or_pitfall')"
          >
            <ThumbsDown class="h-3.5 w-3.5" />
            已过期 / 踩雷
          </button>
        </div>
      </div>

      <div v-if="ratingSuccess" data-testid="rating-success" class="flex items-center gap-2 text-xs text-[#1D6A4A]">
        <CheckCircle2 class="h-4 w-4 shrink-0" />
        <span>{{ ratingSuccess }}</span>
      </div>
      <div v-if="ratingError" data-testid="rating-error" class="flex items-center gap-2 text-xs text-[#B63A35]">
        <AlertCircle class="h-4 w-4 shrink-0" />
        <span>{{ ratingError }}</span>
      </div>
    </section>

    <!-- ========== 后来人已核验现场笔记 ========== -->
    <section class="space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 class="font-editorial text-lg font-semibold text-[#161614]">后来人现场笔记</h3>
          <p class="mt-0.5 text-xs text-[#888278]">仅展示经脱敏与人工核验的实地观察</p>
        </div>
        <button
          type="button"
          class="btn-stone inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium cursor-pointer"
          @click="showSubmitForm = !showSubmitForm"
        >
          <X v-if="showSubmitForm" class="h-3.5 w-3.5" />
          <Plus v-else class="h-3.5 w-3.5" />
          {{ showSubmitForm ? "收起" : "补充一条观察" }}
        </button>
      </div>

      <div v-if="showSubmitForm" class="space-y-3 border-b border-[#E4DFD4] pb-6">
        <div class="grid gap-3 sm:grid-cols-2">
          <select data-testid="exp-venue" v-model="expVenue" class="editorial-input rounded-xl px-3 py-2 text-xs">
            <option value="yunmicheng">软件谷 · 云密城</option>
            <option value="nanjing_south">南京南站</option>
            <option value="tianlongsi">天隆寺地铁站</option>
          </select>
          <input data-testid="exp-date" v-model="expDate" type="date" class="editorial-input font-mono-num rounded-xl px-3 py-2 text-xs" />
        </div>
        <textarea
          data-testid="exp-text"
          v-model="expText"
          rows="3"
          maxlength="500"
          placeholder="写一条对后来人有用的现场观察（5–500字，请勿填手机号或微信号）"
          class="editorial-input w-full rounded-xl p-3 text-xs"
        />
        <div class="flex flex-wrap items-center justify-between gap-3">
          <label class="flex items-center gap-2 text-xs text-[#534F49] cursor-pointer">
            <input data-testid="exp-consent" v-model="expConsent" type="checkbox" class="h-3.5 w-3.5 accent-[#194A3E]" />
            <span>同意自动脱敏并在审核后匿名展示</span>
          </label>
          <button
            data-testid="exp-submit"
            type="button"
            :disabled="expSubmitting"
            class="btn-pine inline-flex items-center gap-1.5 rounded-full px-5 py-2 text-xs font-medium disabled:opacity-50 cursor-pointer"
            @click="submitFieldExperience()"
          >
            <Send class="h-3.5 w-3.5" />
            {{ expSubmitting ? "提交中…" : "提交待核验" }}
          </button>
        </div>
        <div v-if="expError" data-testid="exp-error" class="text-xs text-[#B63A35]">{{ expError }}</div>
        <div v-if="expSuccess" data-testid="exp-success" class="text-xs text-[#1D6A4A]">{{ expSuccess }}</div>
      </div>

      <div
        v-if="store.experienceList.items.length === 0"
        data-testid="public-experiences-empty"
        class="py-6 text-xs text-[#888278]"
      >
        暂无公开现场笔记，欢迎你成为第一位分享者。
      </div>

      <div v-else data-testid="public-experiences-list" class="divide-y divide-[#E4DFD4]">
        <article v-for="exp in store.experienceList.items" :key="exp.id" class="py-3.5 text-sm">
          <div class="flex items-center gap-3 text-xs text-[#888278]">
            <span class="font-semibold text-[#194A3E]">{{ venueNames[exp.venue] }}</span>
            <span class="font-mono-num">{{ exp.observed_on }}</span>
          </div>
          <p class="mt-1 text-[#161614]">{{ exp.safe_text }}</p>
        </article>
      </div>

      <div
        v-if="store.experienceList.my_submissions.length > 0"
        data-testid="my-submissions"
        class="pt-2 text-xs text-[#B36B19]"
      >
        你已提交 {{ store.experienceList.my_submissions.length }} 条观察，当前待核验（审核通过后公开）。
      </div>
    </section>
  </div>
</template>
