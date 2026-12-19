<script setup lang="ts">
import { ref, watch } from "vue";
import { X, Plus, Trash2, Brain, CalendarRange, ArrowRight } from "lucide-vue-next";
import { usePlanStore } from "../stores/usePlanStore";

const store = usePlanStore();
const activeTab = ref<"preferences" | "timeline">("preferences");
const draft = ref("");

watch(
  () => store.showMemoryDrawer,
  (open) => {
    if (open) {
      void store.loadMemories();
      void store.loadTimelineSummary(12);
    }
  }
);

async function handleAdd() {
  const val = draft.value.trim();
  if (val.length < 2) return;
  draft.value = "";
  await store.addUserMemory(val);
}
</script>

<template>
  <Teleport to="body">
    <div
      v-if="store.showMemoryDrawer"
      class="fixed inset-0 z-50 flex justify-end bg-[#161614]/30 backdrop-blur-[2px]"
      @click.self="store.showMemoryDrawer = false"
    >
      <aside
        data-testid="memory-drawer"
        class="flex h-full w-full max-w-[460px] flex-col border-l border-[#E4DFD4] bg-[#F6F4EF] text-[#161614] shadow-2xl"
      >
        <!-- 顶栏 + 双栏目下划线切换 -->
        <div class="border-b border-[#E4DFD4] px-6 pt-5">
          <div class="flex items-center justify-between">
            <div>
              <h2 class="font-editorial text-lg font-semibold text-[#161614]">
                长期记忆与阶段复盘
              </h2>
              <p class="mt-0.5 text-xs text-[#888278]">
                持久化保存你的赴面习惯与跨月轨迹，支持下月行动建议
              </p>
            </div>
            <button
              type="button"
              class="rounded-full p-1.5 text-[#534F49] hover:bg-[#EFECE4] cursor-pointer"
              @click="store.showMemoryDrawer = false"
            >
              <X class="h-5 w-5" />
            </button>
          </div>

          <div class="mt-4 -mb-px flex gap-6 text-xs">
            <button
              type="button"
              class="border-b-2 pb-2.5 font-medium transition cursor-pointer"
              :class="
                activeTab === 'preferences'
                  ? 'border-[#194A3E] text-[#161614] font-semibold'
                  : 'border-transparent text-[#888278] hover:text-[#161614]'
              "
              @click="activeTab = 'preferences'"
            >
              当前偏好 ({{ store.memories.length }})
            </button>
            <button
              data-testid="memory-tab-timeline"
              type="button"
              class="border-b-2 pb-2.5 font-medium transition cursor-pointer"
              :class="
                activeTab === 'timeline'
                  ? 'border-[#194A3E] text-[#161614] font-semibold'
                  : 'border-transparent text-[#888278] hover:text-[#161614]'
              "
              @click="activeTab = 'timeline'; store.loadTimelineSummary(12)"
            >
              多月复盘与下月建议
            </button>
          </div>
        </div>

        <!-- ===== Tab 1：分权重偏好记忆 ===== -->
        <div v-show="activeTab === 'preferences'" class="flex-1 space-y-6 overflow-y-auto px-6 py-5">
          <div class="flex items-center gap-2">
            <input
              v-model="draft"
              type="text"
              maxlength="120"
              placeholder="记住我的习惯，如：预算敏感、算法岗优先…"
              class="editorial-input flex-1 rounded-full px-4 py-2 text-xs"
              @keydown.enter.prevent="handleAdd()"
            />
            <button
              type="button"
              :disabled="draft.trim().length < 2"
              class="btn-pine inline-flex items-center gap-1 rounded-full px-3.5 py-2 text-xs font-medium disabled:opacity-40 cursor-pointer"
              @click="handleAdd()"
            >
              <Plus class="h-3.5 w-3.5" />
              记住
            </button>
          </div>

          <div
            v-if="store.memories.length === 0"
            class="py-12 text-center text-xs leading-6 text-[#888278]"
          >
            <Brain class="mx-auto mb-3 h-7 w-7 text-[#C4BDB0]" />
            暂无已记住的偏好。<br />
            你在对话中提到的住宿、交通与岗位偏好会自动沉淀并按日衰减（×{{ store.memoryMeta.decay_factor }}）。
          </div>

          <div v-else class="divide-y divide-[#E4DFD4]">
            <div
              v-for="m in store.memories"
              :key="m.memory_id"
              class="flex items-start justify-between gap-3 py-3.5"
            >
              <div class="space-y-1">
                <div class="text-sm text-[#161614]">{{ m.content }}</div>
                <div class="font-mono-num flex items-center gap-2 text-[11px] text-[#888278]">
                  <span>权重 {{ m.weight.toFixed(1) }} / 10</span>
                  <span>·</span>
                  <span>{{ m.updated_at.slice(0, 10) }}</span>
                </div>
              </div>
              <button
                type="button"
                class="rounded-lg p-1 text-[#A09A90] hover:bg-[#EFECE4] hover:text-[#B63A35] cursor-pointer"
                title="遗忘此条"
                @click="store.deleteUserMemory(m.memory_id)"
              >
                <Trash2 class="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>

        <!-- ===== Tab 2：近 12 个月多阶段复盘与下月建议 ===== -->
        <div
          v-show="activeTab === 'timeline'"
          data-testid="memory-timeline-panel"
          class="flex-1 space-y-6 overflow-y-auto px-6 py-5"
        >
          <div
            v-if="!store.timelineSummary || store.timelineSummary.total_visits === 0"
            class="py-10 text-center text-xs leading-6 text-[#888278]"
          >
            <CalendarRange class="mx-auto mb-3 h-7 w-7 text-[#C4BDB0]" />
            每次完成行程规划后，系统会自动归档脱敏轨迹。<br />
            积累多月记录后，这里会生成你的跨月阶段总结与下月建议。
            <div class="mt-4">
              <button
                data-testid="seed-demo-episodes"
                type="button"
                class="btn-stone rounded-full bg-white px-4 py-1.5 text-xs font-medium text-[#194A3E] cursor-pointer"
                @click="store.seedDemoLongTermEpisodes()"
              >
                载入 5月比赛 + 6月面试 跨月记忆示例
              </button>
            </div>
          </div>

          <template v-else>
            <!-- 跨月总览总结 -->
            <div class="space-y-2 border-b border-[#E4DFD4] pb-5">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <div class="font-mono-num flex items-center gap-3 text-xs text-[#194A3E]">
                  <span>近 12 个月累计 {{ store.timelineSummary.total_visits }} 次</span>
                  <span>·</span>
                  <span>跨越 {{ store.timelineSummary.months_covered }} 个月份</span>
                </div>
                <button
                  v-if="store.timelineSummary.months_covered < 2"
                  data-testid="seed-demo-episodes"
                  type="button"
                  class="text-[11px] font-medium text-[#194A3E] underline underline-offset-2 cursor-pointer"
                  @click="store.seedDemoLongTermEpisodes()"
                >
                  + 补录 5月/6月 历史演示
                </button>
              </div>
              <p class="text-xs leading-6 text-[#161614]">
                {{ store.timelineSummary.overall_summary }}
              </p>
            </div>

            <!-- 按月时间轴 -->
            <div class="space-y-3">
              <div class="text-xs font-semibold tracking-wider text-[#888278] uppercase">
                分月轨迹复盘
              </div>
              <div class="divide-y divide-[#E4DFD4]">
                <div
                  v-for="m in store.timelineSummary.monthly_recaps"
                  :key="m.month"
                  class="space-y-1.5 py-3.5 first:pt-1"
                >
                  <div class="flex items-baseline justify-between">
                    <span class="font-mono-num text-sm font-semibold text-[#161614]">
                      {{ m.month }}
                    </span>
                    <span class="font-mono-num text-xs text-[#534F49]">
                      {{ m.visit_count }} 次 · 预估 ¥{{ m.total_budget }}
                    </span>
                  </div>
                  <div
                    v-if="m.companies.length > 0 || m.roles.length > 0"
                    class="flex flex-wrap gap-1.5 text-[11px] text-[#194A3E]"
                  >
                    <span v-for="c in m.companies" :key="c">#{{ c }}</span>
                    <span v-for="r in m.roles" :key="r" class="text-[#534F49]">[{{ r }}]</span>
                  </div>
                  <p class="text-xs leading-5 text-[#534F49]">{{ m.highlight }}</p>
                </div>
              </div>
            </div>

            <!-- 下个月针对性行动建议 -->
            <div
              v-if="store.timelineSummary.next_month_advice.length > 0"
              class="rounded-2xl bg-[#194A3E] p-4 text-[#F6F4EF]"
            >
              <div class="text-[11px] font-semibold tracking-wider text-[#F6F4EF]/75 uppercase">
                下月行动建议 Advice
              </div>
              <ul class="mt-2.5 space-y-2 text-xs leading-6">
                <li
                  v-for="adv in store.timelineSummary.next_month_advice"
                  :key="adv"
                  class="flex items-start gap-2"
                >
                  <ArrowRight class="mt-1 h-3.5 w-3.5 shrink-0 text-[#A7F3D0]" />
                  <span>{{ adv }}</span>
                </li>
              </ul>
            </div>
          </template>
        </div>

        <!-- 底部安全提示与清空 -->
        <div class="flex items-center justify-between border-t border-[#E4DFD4] px-6 py-4 text-xs">
          <span class="text-[#888278]">仅存于当前会话，绝不保存联系方式</span>
          <button
            v-if="activeTab === 'preferences' && store.memories.length > 0"
            type="button"
            class="font-medium text-[#B63A35] hover:underline cursor-pointer"
            @click="store.clearAllMemories()"
          >
            清空偏好
          </button>
        </div>
      </aside>
    </div>
  </Teleport>
</template>
