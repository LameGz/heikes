<script setup lang="ts">
import { computed, ref } from "vue";
import {
  Search,
  ExternalLink,
  ShieldAlert,
  Loader2,
  MapPin,
  BookOpenCheck,
} from "lucide-vue-next";
import { usePlanStore } from "../stores/usePlanStore";
import HighlightedPost from "../components/HighlightedPost.vue";
import StatusBadge from "../components/StatusBadge.vue";
import {
  AD_LABEL,
  FACT_LABEL,
  FIT_LABEL,
  KIND_LABEL,
  LIGHT_PRIORITY,
  formatReason,
} from "../utils/labels";

const store = usePlanStore();
const selectedClaimId = ref<string | null>(null);
const companyQuery = ref("");
const activePostId = ref<string>("all");
const webCategoryFilter = ref<"all" | "company_role" | "community_guide">("all");

const valleyCompanies = ["中兴 算法", "华为 后端", "润和软件", "浩鲸科技", "亚信科技"];

const filteredWebIntel = computed(() => {
  if (webCategoryFilter.value === "all") return store.webIntel;
  return store.webIntel.filter((item) => item.category === webCategoryFilter.value);
});

/**
 * 归并同一原句拆出的重复断言（如“地铁10分钟直达云密城”、“天隆寺出来天天有免费接驳车”），
 * 保留最高风险等级并合并全部中文依据，杜绝页面出现两条一模一样的重复条目！
 */
const mergedClaimPairs = computed(() => {
  const map = new Map<
    string,
    {
      claimId: string;
      claim: (typeof store.claimPairs)[number]["claim"];
      verdict: (typeof store.claimPairs)[number]["verdict"];
      mergedReasons: string[];
      mergedActions: string[];
    }
  >();

  for (const item of store.claimPairs) {
    const key = `${item.claim.kind}::${item.claim.quote.trim()}`;
    const reasons = (item.verdict?.reasons ?? []).map(formatReason);
    const action = item.verdict?.action ?? "";
    const existing = map.get(key);
    if (!existing) {
      map.set(key, {
        claimId: item.claimId,
        claim: item.claim,
        verdict: item.verdict,
        mergedReasons: Array.from(new Set(reasons)),
        mergedActions: action ? [action] : [],
      });
    } else {
      for (const r of reasons) {
        if (!existing.mergedReasons.includes(r)) existing.mergedReasons.push(r);
      }
      if (action && !existing.mergedActions.includes(action)) {
        existing.mergedActions.push(action);
      }
      const curPri = LIGHT_PRIORITY[item.verdict?.light ?? "green"];
      const prevPri = LIGHT_PRIORITY[existing.verdict?.light ?? "green"];
      if (curPri > prevPri) {
        existing.claimId = item.claimId;
        existing.verdict = item.verdict;
      }
    }
  }
  return Array.from(map.values());
});

function handleSelectClaim(claimId: string) {
  selectedClaimId.value = claimId;
  store.openEvidenceByClaim(claimId);
}

async function queryCompany(nameOverride?: string) {
  const query = (nameOverride ?? companyQuery.value).trim();
  if (!query || store.orchestrating) return;
  companyQuery.value = "";
  await store.submitIntentOrchestration(
    `帮我查一下南京软件谷「${query}」的面试经验、岗位准备与全网攻略，并结合小红书和牛客核验真假`,
    true
  );
}

async function focusPost(postId: string) {
  activePostId.value = postId;
  if (postId === "all") return;
  const target = store.communityPosts.find((p) => p.id === postId);
  if (target) {
    await store.verifySingleCommunityPost(target);
  }
}
</script>

<template>
  <div class="space-y-12">
    <!-- ========== 1. 目标公司与岗位面试方式方法（提纯融合：公司档案 + TinyFish 清洗面经） ========== -->
    <section data-testid="company-intel-section" class="space-y-7 border-b border-[#E4DFD4] pb-10">
      <div class="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div class="text-xs font-medium tracking-[0.12em] text-[#194A3E] uppercase">
            Company & Role Prep
          </div>
          <div class="mt-1.5 flex flex-wrap items-baseline gap-3">
            <h2 class="font-editorial text-2xl font-semibold text-[#161614] sm:text-3xl">
              {{ store.companyIntel?.company_name ?? "南京软件谷 · 云密城入驻科技企业" }}
            </h2>
            <span
              v-if="store.parsedIntent?.target_role"
              class="text-sm font-semibold text-[#194A3E]"
            >
              · {{ store.parsedIntent.target_role }}岗
            </span>
          </div>
          <p
            v-if="store.companyIntel"
            class="mt-1.5 flex flex-wrap items-center gap-3 text-xs text-[#534F49]"
          >
            <span>{{ store.companyIntel.industry }}</span>
            <span class="text-[#CEC7B9]">·</span>
            <span class="inline-flex items-center gap-1">
              <MapPin class="h-3.5 w-3.5 text-[#194A3E]" />
              {{ store.companyIntel.park_location }}
              <template v-if="store.companyIntel.distance_to_yunmicheng_km !== null">
                （距云密城约 {{ store.companyIntel.distance_to_yunmicheng_km }} km）
              </template>
            </span>
          </p>
        </div>

        <!-- 公司 + 岗位复合搜索 -->
        <div class="flex items-center rounded-full border border-[#D8D2C5] bg-white px-3.5 py-1.5">
          <input
            v-model="companyQuery"
            type="text"
            placeholder="搜公司+岗位，如 华为 算法…"
            class="w-48 bg-transparent text-xs text-[#161614] placeholder:text-[#A09A90] focus:outline-none"
            @keydown.enter.prevent="queryCompany()"
          />
          <button
            type="button"
            :disabled="store.orchestrating || !companyQuery.trim()"
            class="text-[#534F49] hover:text-[#194A3E] disabled:opacity-35 cursor-pointer"
            @click="queryCompany()"
          >
            <Loader2 v-if="store.orchestrating" class="h-3.5 w-3.5 animate-spin" />
            <Search v-else class="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      <div class="flex flex-wrap items-center gap-2 text-xs">
        <span class="text-[#888278]">快速切换：</span>
        <button
          v-for="name in valleyCompanies"
          :key="name"
          type="button"
          :disabled="store.orchestrating"
          class="rounded-full border border-[#E4DFD4] bg-white px-3 py-1 text-[#35332F] transition hover:border-[#194A3E] hover:text-[#194A3E] disabled:opacity-40 cursor-pointer"
          @click="queryCompany(name)"
        >
          {{ name }}
        </button>
      </div>

      <!-- 提纯后的岗位面试方式方法（来自 TinyFish 清洗结果 + 软件谷企业档案） -->
      <div
        v-if="store.rolePrepBrief"
        data-testid="role-prep-brief"
        class="space-y-4 border-l-2 border-[#194A3E] bg-[#E9F1EE]/45 px-5 py-4"
      >
        <div class="flex items-center gap-2 text-xs font-semibold text-[#194A3E]">
          <BookOpenCheck class="h-4 w-4" />
          <span>{{ store.rolePrepBrief.headline }}</span>
        </div>

        <div class="grid gap-6 md:grid-cols-3 text-xs leading-6 text-[#161614]">
          <div class="space-y-1.5">
            <div class="font-semibold text-[#194A3E]">面试流程与节奏</div>
            <ul class="space-y-1 text-[#35332F]">
              <li v-for="f in store.rolePrepBrief.interview_format" :key="f">· {{ f }}</li>
            </ul>
          </div>
          <div class="space-y-1.5">
            <div class="font-semibold text-[#194A3E]">岗位准备方式方法</div>
            <ul class="space-y-1 text-[#35332F]">
              <li v-for="m in store.rolePrepBrief.prep_methods" :key="m">· {{ m }}</li>
            </ul>
          </div>
          <div class="space-y-1.5">
            <div class="font-semibold text-[#B63A35]">高频避坑提醒</div>
            <ul class="space-y-1 text-[#35332F]">
              <li v-for="p in store.rolePrepBrief.pitfalls" :key="p">· {{ p }}</li>
            </ul>
          </div>
        </div>
      </div>

      <!-- 企业档案补充 -->
      <div v-if="store.companyIntel" class="grid gap-10 pt-1 md:grid-cols-2">
        <div class="space-y-2.5">
          <div class="text-xs font-semibold tracking-wider text-[#194A3E] uppercase">
            园区与门禁提示
          </div>
          <p class="text-sm leading-6 text-[#161614]">{{ store.companyIntel.gate_tips }}</p>
          <ul class="space-y-1.5 pt-1 text-xs leading-6 text-[#534F49]">
            <li v-for="f in store.companyIntel.interview_focus" :key="f">· {{ f }}</li>
          </ul>
        </div>

        <div class="space-y-2.5 md:border-l md:border-[#E4DFD4] md:pl-10">
          <div class="text-xs font-semibold tracking-wider text-[#888278] uppercase">
            公开渠道常见关注点
          </div>
          <ul class="space-y-1.5 text-xs leading-6 text-[#35332F]">
            <li v-for="n in store.companyIntel.reputation_notes" :key="n">· {{ n }}</li>
          </ul>
          <p class="pt-1 text-[11px] text-[#888278]">{{ store.companyIntel.disclaimer }}</p>
        </div>
      </div>
    </section>

    <!-- ========== 2. 清洗后的实时全网参考来源（已滤除无关购物广告与乱码） ========== -->
    <section
      v-if="store.webIntel.length > 0"
      data-testid="tinyfish-web-intel"
      class="space-y-5 border-b border-[#E4DFD4] pb-10"
    >
      <div class="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 class="font-editorial text-xl font-semibold text-[#161614]">
            已清洗的全网面经与落脚参考（共 {{ store.webIntel.length }} 篇有效来源）
          </h2>
          <p class="mt-1 text-xs text-[#888278]">
            已自动剔除无关广告与乱码符号，点击标题直达原帖
          </p>
        </div>

        <div class="flex items-center gap-4 text-xs">
          <button
            v-for="tab in [
              { id: 'all' as const, label: `全部 (${store.webIntel.length})` },
              { id: 'company_role' as const, label: '公司与岗位面经' },
              { id: 'community_guide' as const, label: '园区与交通参考' },
            ]"
            :key="tab.id"
            type="button"
            class="border-b-2 pb-1 transition cursor-pointer"
            :class="
              webCategoryFilter === tab.id
                ? 'border-[#194A3E] font-semibold text-[#161614]'
                : 'border-transparent text-[#888278] hover:text-[#161614]'
            "
            @click="webCategoryFilter = tab.id"
          >
            {{ tab.label }}
          </button>
        </div>
      </div>

      <div class="divide-y divide-[#E4DFD4]">
        <article
          v-for="item in filteredWebIntel"
          :key="item.url"
          class="py-4 first:pt-1"
        >
          <div class="flex flex-wrap items-baseline justify-between gap-2">
            <a
              :href="item.url"
              target="_blank"
              rel="noopener noreferrer"
              class="group inline-flex items-baseline gap-1.5 text-[15px] font-semibold text-[#161614] hover:text-[#194A3E]"
            >
              <span class="group-hover:underline">{{ item.title }}</span>
              <ExternalLink class="h-3.5 w-3.5 shrink-0 text-[#888278] group-hover:text-[#194A3E]" />
            </a>
            <div class="flex items-center gap-2 text-[11px] text-[#888278]">
              <span class="font-mono-num">{{ item.site_name }}</span>
              <span>·</span>
              <span class="text-[#194A3E]">
                {{ item.category === "company_role" ? "公司面经" : "园区参考" }}
              </span>
            </div>
          </div>
          <p class="mt-1.5 max-w-[78ch] text-xs leading-6 text-[#534F49]">
            {{ item.snippet }}
          </p>
        </article>
      </div>
    </section>

    <!-- ========== 3. 常见网传说法政策避坑核验（已去重、全中文依据） ========== -->
    <section class="space-y-6">
      <div class="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 class="font-editorial text-xl font-semibold text-[#161614]">
            常见攻略说法避坑核验（对照南京官方政策）
          </h2>
          <p class="mt-1 text-xs text-[#534F49] font-mono-num">
            归并后 {{ mergedClaimPairs.length }} 条关键说法 · 点击可查阅南京官方政策原文
          </p>
        </div>

        <div
          v-if="store.communityPosts.length > 0"
          data-testid="community-posts-shelf"
          class="flex flex-wrap items-center gap-1.5 text-xs"
        >
          <button
            v-for="post in store.communityPosts"
            :key="post.id"
            :data-testid="`community-post-${post.id}`"
            type="button"
            class="rounded-full border px-3 py-1 transition cursor-pointer"
            :class="
              activePostId === post.id
                ? 'border-[#194A3E] bg-[#194A3E] text-white'
                : 'border-[#E4DFD4] bg-white text-[#534F49] hover:border-[#194A3E]'
            "
            @click="focusPost(post.id)"
          >
            {{ post.platform }} · {{ post.title.slice(0, 12) }}{{ post.title.length > 12 ? "…" : "" }}
          </button>
        </div>
      </div>

      <div
        v-if="mergedClaimPairs.length === 0"
        class="py-10 text-center text-sm text-[#888278]"
      >
        当前行程暂无待核验的网传说法。
      </div>

      <div v-else class="grid gap-10 lg:grid-cols-12">
        <div class="lg:col-span-5">
          <HighlightedPost
            :raw-text="store.rawPostText"
            :pairs="store.claimPairs"
            :selected-claim-id="selectedClaimId"
            @select="handleSelectClaim"
          />
        </div>

        <div class="divide-y divide-[#E4DFD4] lg:col-span-7 lg:border-l lg:border-[#E4DFD4] lg:pl-10">
          <article
            v-for="item in mergedClaimPairs"
            :key="item.claimId"
            :data-testid="`claim-card-${item.claimId}`"
            class="py-5 first:pt-0"
          >
            <div class="flex flex-wrap items-start justify-between gap-2">
              <div>
                <span class="text-[11px] font-medium text-[#888278]">
                  {{ KIND_LABEL[item.claim.kind] }}
                </span>
                <h3 class="mt-0.5 text-[15px] font-semibold text-[#161614]">
                  “{{ item.claim.quote }}”
                </h3>
              </div>
              <StatusBadge v-if="item.verdict" :light="item.verdict.light" />
            </div>

            <div
              v-if="item.verdict"
              class="mt-2 flex flex-wrap items-center gap-3 text-xs text-[#888278]"
            >
              <span>事实：{{ FACT_LABEL[item.verdict.fact] }}</span>
              <span>·</span>
              <span>对你：{{ FIT_LABEL[item.verdict.fit] }}</span>
              <span
                v-if="item.verdict.ad !== 'none'"
                class="inline-flex items-center gap-1 font-semibold text-[#B63A35]"
              >
                <ShieldAlert class="h-3.5 w-3.5" />
                {{ AD_LABEL[item.verdict.ad] }}
              </span>
            </div>

            <p
              v-if="item.mergedReasons.length > 0"
              class="mt-2 text-xs leading-6 text-[#534F49]"
              :data-testid="
                item.claim.kind === 'shuttle_transit' ? 'shuttle-reason' : undefined
              "
            >
              {{ item.mergedReasons.join("；") }}
            </p>

            <div
              v-if="item.verdict"
              class="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs"
            >
              <span class="font-medium text-[#194A3E]">
                建议：{{ item.mergedActions[0] }}
              </span>
              <button
                :data-testid="`open-evidence-${item.claimId}`"
                type="button"
                class="font-medium text-[#534F49] underline decoration-[#CEC7B9] underline-offset-4 hover:text-[#194A3E] cursor-pointer"
                @click="handleSelectClaim(item.claimId)"
              >
                查看官方依据 →
              </button>
            </div>
          </article>
        </div>
      </div>
    </section>
  </div>
</template>
