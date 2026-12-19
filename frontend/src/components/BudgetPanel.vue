<script setup lang="ts">
import { computed, ref } from "vue";
import { Trash2, RotateCcw, Sparkles, Check } from "lucide-vue-next";
import { usePlanStore } from "../stores/usePlanStore";
import type { BudgetCategory } from "../types/api";

const store = usePlanStore();
const editingId = ref<string | null>(null);
const draftPrice = ref<number>(0);

const categoryMeta: Record<BudgetCategory, { label: string; color: string }> = {
  intercity: { label: "城际交通", color: "#194A3E" },
  local_transit: { label: "市内地铁与接驳", color: "#4B7F72" },
  lodging: { label: "在宁住宿", color: "#B87A4B" },
  meals: { label: "餐饮简餐", color: "#8C9A8E" },
  contingency: { label: "打印与应急", color: "#B8B1A5" },
};

const categoryShares = computed(() => {
  const total = Math.max(1, store.budgetTotal);
  return (Object.keys(categoryMeta) as BudgetCategory[])
    .map((key) => {
      const amount = store.budgetByCategory[key] ?? 0;
      return {
        key,
        label: categoryMeta[key].label,
        color: categoryMeta[key].color,
        amount,
        pct: Math.round((amount / total) * 100),
      };
    })
    .filter((c) => c.amount > 0);
});

function startEdit(id: string, currentUnitPrice: number) {
  editingId.value = id;
  draftPrice.value = currentUnitPrice;
}

function commitEdit(id: string) {
  store.updateBudgetItemUnitPrice(id, Number(draftPrice.value) || 0);
  editingId.value = null;
}
</script>

<template>
  <section data-testid="budget-panel" class="space-y-10">
    <!-- 顶部非对称财务刊头 -->
    <div class="grid items-end gap-8 border-b border-[#E4DFD4] pb-8 lg:grid-cols-12">
      <div class="space-y-2 lg:col-span-7">
        <div class="text-xs font-medium tracking-[0.12em] text-[#194A3E] uppercase">
          Budget Ledger
        </div>
        <h2 class="font-editorial text-2xl font-semibold text-[#161614] sm:text-3xl">
          本次来宁花销预算单
        </h2>
        <p class="text-sm text-[#534F49]">
          {{ store.budgetNote }}，支持一键对比“申领宁青驿站免费住”与“自订酒店”。
        </p>
      </div>

      <!-- 宁青驿站省钱一键对比开关 -->
      <div class="flex flex-wrap items-center justify-between gap-4 lg:col-span-5 lg:justify-end">
        <button
          data-testid="toggle-youth-station"
          type="button"
          class="inline-flex items-center gap-2.5 rounded-full border px-4 py-2 text-xs font-medium transition cursor-pointer"
          :class="
            store.useYouthStation
              ? 'border-[#194A3E] bg-[#194A3E] text-white'
              : 'border-[#CEC7B9] bg-white text-[#161614] hover:bg-[#EFECE4]'
          "
          @click="store.refreshBudget(!store.useYouthStation)"
        >
          <Sparkles class="h-3.5 w-3.5" />
          <span>
            {{
              store.useYouthStation
                ? `已切换：宁青驿站免费住（省 ¥${store.potentialYouthSaving}）`
                : `试试申请宁青驿站（可省约 ¥${store.potentialYouthSaving}）`
            }}
          </span>
        </button>
      </div>
    </div>

    <!-- 主体：左 7 栏账单细线明细 + 右 5 栏总金额与结构占比 -->
    <div class="grid gap-12 lg:grid-cols-12">
      <!-- 左侧账单列表 -->
      <div class="space-y-6 lg:col-span-7">
        <div class="divide-y divide-[#E4DFD4]">
          <div
            v-for="item in store.budgetItems"
            :key="item.id"
            :data-testid="`budget-row-${item.id}`"
            class="flex flex-wrap items-start justify-between gap-4 py-4 first:pt-0"
          >
            <div class="min-w-0 flex-1 space-y-1">
              <div class="flex items-center gap-2.5">
                <span
                  class="h-2 w-2 shrink-0 rounded-full"
                  :style="{ backgroundColor: categoryMeta[item.category].color }"
                />
                <span class="text-xs font-medium text-[#888278]">
                  {{ categoryMeta[item.category].label }}
                </span>
                <span v-if="item.quantity > 1" class="font-mono-num text-[11px] text-[#888278]">
                  × {{ item.quantity }}
                </span>
              </div>
              <div class="text-[15px] font-semibold text-[#161614]">{{ item.title }}</div>
              <p class="text-xs leading-5 text-[#534F49]">{{ item.note }}</p>
            </div>

            <!-- 金额与行内编辑 -->
            <div class="flex shrink-0 items-center gap-3">
              <div v-if="editingId === item.id" class="flex items-center gap-1.5">
                <span class="text-xs text-[#888278]">单价 ¥</span>
                <input
                  v-model.number="draftPrice"
                  type="number"
                  min="0"
                  max="99999"
                  class="editorial-input font-mono-num w-20 rounded-lg px-2 py-1 text-right text-sm"
                  @keydown.enter.prevent="commitEdit(item.id)"
                />
                <button
                  type="button"
                  class="btn-pine rounded-lg p-1.5 cursor-pointer"
                  title="保存单价"
                  @click="commitEdit(item.id)"
                >
                  <Check class="h-3.5 w-3.5" />
                </button>
              </div>

              <button
                v-else
                type="button"
                class="font-mono-num rounded-lg px-2 py-1 text-base font-semibold text-[#161614] transition hover:bg-[#EFECE4] cursor-pointer"
                title="点击修改单价"
                @click="startEdit(item.id, item.unit_price)"
              >
                ¥{{ item.amount }}
              </button>

              <button
                type="button"
                class="rounded-lg p-1.5 text-[#A09A90] transition hover:bg-[#EFECE4] hover:text-[#B63A35] cursor-pointer"
                title="移出预算"
                @click="store.removeBudgetItem(item.id)"
              >
                <Trash2 class="h-4 w-4" />
              </button>
            </div>
          </div>
        </div>

        <!-- 已移除可恢复区 -->
        <div
          v-if="store.removedBudgetItems.length > 0"
          class="border-t border-[#E4DFD4] pt-4"
        >
          <div class="mb-2 text-xs text-[#888278]">已移出项目（点击恢复）</div>
          <div class="flex flex-wrap gap-2">
            <button
              v-for="rm in store.removedBudgetItems"
              :key="rm.id"
              type="button"
              class="inline-flex items-center gap-1.5 rounded-full border border-[#E4DFD4] bg-white px-3 py-1 text-xs text-[#534F49] hover:border-[#194A3E] hover:text-[#194A3E] cursor-pointer"
              @click="store.restoreBudgetItem(rm.id)"
            >
              <RotateCcw class="h-3 w-3" />
              {{ rm.title }} (¥{{ rm.amount }})
            </button>
          </div>
        </div>
      </div>

      <!-- 右侧：总花销大字排印 + 极简比例条 -->
      <aside class="space-y-6 lg:col-span-5 lg:border-l lg:border-[#E4DFD4] lg:pl-10">
        <div>
          <div class="text-xs font-medium tracking-wider text-[#888278] uppercase">
            预计总花销
          </div>
          <div class="mt-2 flex items-baseline gap-1">
            <span class="font-editorial text-2xl text-[#534F49]">¥</span>
            <span
              data-testid="budget-total"
              class="font-editorial font-mono-num text-5xl font-semibold tracking-tight text-[#161614]"
            >
              {{ store.budgetTotal }}
            </span>
          </div>
          <p
            v-if="store.useYouthStation && store.potentialYouthSaving > 0"
            class="mt-2 text-xs font-medium text-[#1D6A4A]"
          >
            若通过宁青驿站免费入住审核，相比自订酒店可省下约 ¥{{ store.potentialYouthSaving }}。
          </p>
          <p v-else class="mt-2 text-xs text-[#888278]">
            点击左侧任意金额可按实际车票或房价即时重算。
          </p>
        </div>

        <!-- 极简水平占比条 -->
        <div class="space-y-3">
          <div class="flex h-2.5 w-full overflow-hidden rounded-full bg-[#EFECE4]">
            <div
              v-for="seg in categoryShares"
              :key="seg.key"
              :style="{ width: `${seg.pct}%`, backgroundColor: seg.color }"
              class="h-full transition-all duration-300"
              :title="`${seg.label}：¥${seg.amount}`"
            />
          </div>

          <ul class="space-y-2.5 pt-2">
            <li
              v-for="seg in categoryShares"
              :key="'legend-' + seg.key"
              class="flex items-center justify-between text-xs"
            >
              <span class="flex items-center gap-2 text-[#534F49]">
                <span
                  class="h-2.5 w-2.5 rounded-full"
                  :style="{ backgroundColor: seg.color }"
                />
                {{ seg.label }}
              </span>
              <span class="font-mono-num font-medium text-[#161614]">
                ¥{{ seg.amount }} <span class="text-[#888278]">({{ seg.pct }}%)</span>
              </span>
            </li>
          </ul>
        </div>
      </aside>
    </div>
  </section>
</template>
