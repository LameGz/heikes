<script setup lang="ts">
import { onMounted, ref } from "vue";
import {
  Share2,
  CalendarClock,
  RefreshCw,
  Brain,
  Plus,
} from "lucide-vue-next";
import { usePlanStore, type WorkspaceSection } from "./stores/usePlanStore";
import IntakeView from "./views/IntakeView.vue";
import OverviewView from "./views/OverviewView.vue";
import VerifierView from "./views/VerifierView.vue";
import VenueExperienceView from "./views/VenueExperienceView.vue";
import MetroRouteExplorer from "./components/MetroRouteExplorer.vue";
import BudgetPanel from "./components/BudgetPanel.vue";
import FloatingAIChat from "./components/FloatingAIChat.vue";
import MemoryDrawer from "./components/MemoryDrawer.vue";
import EvidenceDrawer from "./components/EvidenceDrawer.vue";
import PushModal from "./components/PushModal.vue";
import ProviderStatusBanner from "./components/ProviderStatusBanner.vue";
import ShareCardRespondView from "./components/ShareCardRespondView.vue";
import { PURPOSE_LABEL } from "./utils/labels";

const store = usePlanStore();
const showTimeAdjust = ref(false);
const publicShareId = ref<string | null>(
  typeof window !== "undefined"
    ? new URLSearchParams(window.location.search).get("share")
    : null
);

const workspaceTabs: {
  id: WorkspaceSection;
  label: string;
  testId: string;
}[] = [
  { id: "overview", label: "总览", testId: "nav-cards" },
  { id: "route", label: "地铁与路线", testId: "nav-map" },
  { id: "budget", label: "花销预算", testId: "nav-budget" },
  { id: "community", label: "经验与公司", testId: "nav-verifier" },
  { id: "venue", label: "现场与评价", testId: "nav-venue" },
];

async function applyQuickDateChange() {
  store.enforceBoardingClamp();
  await store.triggerRecalculate();
  showTimeAdjust.value = false;
}

onMounted(() => {
  void store.ensureCatalogLoaded();
  void store.loadMemories();
});
</script>

<template>
  <div class="min-h-screen bg-[#F6F4EF] text-[#161614]">
    <!-- ========== 公开求证卡独立页面（?share=<id>，物理隔离零行程泄露） ========== -->
    <template v-if="publicShareId">
      <ShareCardRespondView :share-id="publicShareId" />
    </template>

    <!-- ========== 模式 A：非对称杂志分栏首页 ========== -->
    <template v-else-if="store.isLandingMode">
      <IntakeView />
    </template>

    <!-- ========== 模式 B：金陵暖纸无框指南工作台 ========== -->
    <template v-else>
      <!-- 顶部安静刊头 + 细线导航 -->
      <header class="sticky top-0 z-30 border-b border-[#E4DFD4] bg-[#F6F4EF]/92 backdrop-blur-md">
        <div class="mx-auto max-w-[1200px] px-5 sm:px-8">
          <!-- 第一行：刊名 · 行程摘要 · 轻操作 -->
          <div class="flex flex-wrap items-center justify-between gap-3 py-4">
            <div class="flex flex-wrap items-baseline gap-4">
              <button
                type="button"
                class="font-editorial text-lg font-bold tracking-tight text-[#161614] hover:text-[#194A3E] cursor-pointer"
                @click="store.backToLanding()"
              >
                赴面 · 南京
              </button>

              <!-- 行程一句摘要 + 按需点开“改个时间” -->
              <div class="relative flex items-center gap-2 text-xs text-[#534F49] font-mono-num">
                <span>
                  {{ store.eventDate }} {{ store.eventTime }} · {{ store.arrivalHub }} → 云密城 ·
                  {{ store.purpose === "interview" ? "面试 / 考试" : PURPOSE_LABEL[store.purpose] }}
                </span>
                <button
                  type="button"
                  class="inline-flex items-center gap-1 rounded-full border border-[#D8D2C5] px-2.5 py-0.5 font-sans text-[11px] font-medium text-[#194A3E] hover:bg-[#EFECE4] cursor-pointer"
                  @click="showTimeAdjust = !showTimeAdjust"
                >
                  <CalendarClock class="h-3 w-3" />
                  改个时间
                </button>

                <!-- 迷你按需改期浮层 -->
                <div
                  v-if="showTimeAdjust"
                  class="editorial-sheet absolute top-8 left-0 z-40 w-72 space-y-3 p-4 font-sans text-xs shadow-xl"
                >
                  <div class="font-semibold text-[#161614]">临时换个日期看看</div>
                  <div class="grid grid-cols-2 gap-2.5">
                    <div>
                      <label class="mb-1 block text-[11px] text-[#888278]">活动日期</label>
                      <input
                        data-testid="event-date"
                        v-model="store.eventDate"
                        type="date"
                        class="editorial-input font-mono-num w-full rounded-lg px-2 py-1.5"
                      />
                    </div>
                    <div>
                      <label class="mb-1 block text-[11px] text-[#888278]">乘接驳时间</label>
                      <input
                        data-testid="boarding-time"
                        v-model="store.boardingTime"
                        type="time"
                        class="editorial-input font-mono-num w-full rounded-lg px-2 py-1.5"
                      />
                    </div>
                  </div>
                  <button
                    data-testid="recalculate"
                    type="button"
                    :disabled="store.recalculating"
                    class="btn-pine flex w-full items-center justify-center gap-1.5 rounded-full py-2 font-medium cursor-pointer"
                    @click="applyQuickDateChange()"
                  >
                    <RefreshCw class="h-3.5 w-3.5" :class="{ 'animate-spin': store.recalculating }" />
                    {{ store.recalculating ? "同步更新中…" : "更新路线与预算" }}
                  </button>
                </div>
              </div>
            </div>

            <!-- 右侧极简操作组 -->
            <div class="flex items-center gap-2 text-xs">
              <button
                data-testid="open-memory-drawer"
                type="button"
                class="btn-stone inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 font-medium cursor-pointer"
                @click="store.showMemoryDrawer = true"
              >
                <Brain class="h-3.5 w-3.5 text-[#194A3E]" />
                <span>偏好记忆</span>
                <span
                  v-if="store.memories.length > 0"
                  class="font-mono-num text-[11px] text-[#194A3E]"
                >
                  {{ store.memories.length }}
                </span>
              </button>

              <button
                data-testid="header-push-btn"
                type="button"
                class="btn-stone inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 font-medium cursor-pointer"
                @click="store.showPushModal = true"
              >
                <Share2 class="h-3.5 w-3.5" />
                推送 / 日历
              </button>

              <button
                data-testid="nav-intake"
                type="button"
                class="btn-pine inline-flex items-center gap-1 rounded-full px-3.5 py-1.5 font-medium cursor-pointer"
                @click="store.backToLanding()"
              >
                <Plus class="h-3.5 w-3.5" />
                新提问
              </button>
            </div>
          </div>

          <!-- 第二行：杂志式下划线栏目导航（无盒无胶囊噪音） -->
          <nav class="-mb-px flex flex-wrap items-center gap-6" aria-label="栏目切换">
            <button
              v-for="tab in workspaceTabs"
              :key="tab.id"
              :data-testid="tab.testId"
              type="button"
              class="relative pb-3 text-sm transition cursor-pointer"
              :class="
                store.workspaceSection === tab.id
                  ? 'font-semibold text-[#161614]'
                  : 'text-[#888278] hover:text-[#161614]'
              "
              @click="store.goSection(tab.id)"
            >
              <span>{{ tab.label }}</span>
              <span
                v-if="tab.id === 'budget' && store.budgetTotal > 0"
                class="font-mono-num ml-1.5 text-[11px] text-[#888278]"
              >
                ¥{{ store.budgetTotal }}
              </span>
              <span
                v-if="tab.id === 'community' && store.lightSummary.red > 0"
                class="ml-1.5 inline-block h-1.5 w-1.5 rounded-full bg-[#B63A35] align-middle"
              />
              <span
                v-if="store.workspaceSection === tab.id"
                class="absolute right-0 bottom-0 left-0 h-[2px] bg-[#194A3E]"
              />
            </button>
          </nav>
        </div>
      </header>

      <!-- 主内容区（高留白、直接排版于暖纸之上，彻底零套娃！） -->
      <main class="mx-auto max-w-[1200px] px-5 pt-9 pb-24 sm:px-8">
        <ProviderStatusBanner
          class="mb-7"
          :providers="store.providers"
          :coverage="store.coverage"
          :status="store.planStatus"
        />

        <div v-show="store.workspaceSection === 'overview'">
          <OverviewView />
        </div>

        <div v-show="store.workspaceSection === 'route'">
          <MetroRouteExplorer :visible="store.workspaceSection === 'route'" />
        </div>

        <div v-show="store.workspaceSection === 'budget'">
          <BudgetPanel />
        </div>

        <div v-show="store.workspaceSection === 'community'">
          <VerifierView />
        </div>

        <div v-show="store.workspaceSection === 'venue'">
          <VenueExperienceView />
        </div>
      </main>

      <!-- 左下角上下文伴随 AI 问答 -->
      <FloatingAIChat />
    </template>

    <!-- 全局抽屉与弹窗 -->
    <MemoryDrawer />
    <EvidenceDrawer />
    <PushModal />
  </div>
</template>
