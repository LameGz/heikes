<script setup lang="ts">
import { ref } from "vue";
import { Send, X, MessageCircle, Loader2, RefreshCw } from "lucide-vue-next";
import { usePlanStore } from "../stores/usePlanStore";
import { apiClient } from "../api/client";

interface ChatMsg {
  role: "user" | "assistant";
  content: string;
  suggestReplan?: boolean;
  originalQuery?: string;
}

const store = usePlanStore();
const open = ref(false);
const input = ref("");
const sending = ref(false);
const history = ref<ChatMsg[]>([]);

const quickQuestions = [
  "从天隆寺 3 号口去云密城要走多久？",
  "如果申请到宁青驿站，这次一共要花多少钱？",
  "面试当天降温，怎么穿既得体又不冷？",
];

async function send(textOverride?: string) {
  const q = (textOverride ?? input.value).trim();
  if (!q || sending.value) return;
  input.value = "";
  history.value.push({ role: "user", content: q });
  sending.value = true;

  try {
    const res = await apiClient.chatWithPlan({
      message: q,
      plan_context: store.buildPlanContextSnapshot(),
      history: history.value.slice(-8).map((m) => ({
        role: m.role,
        content: m.content,
      })),
      use_live_llm: true,
    });
    history.value.push({
      role: "assistant",
      content: res.reply,
      suggestReplan: res.suggest_replan,
      originalQuery: q,
    });
    void store.loadMemories();
  } catch {
    // 若后端 v3.1 /plan/chat 尚未挂载，优雅降级为直接重新编排或本地提示
    const ok = await store.submitIntentOrchestration(q, false);
    history.value.push({
      role: "assistant",
      content:
        (ok && store.hybridSummary) ||
        store.errorMessage ||
        "已为你更新当前方案，请在页面中查看最新明细。",
    });
  } finally {
    sending.value = false;
  }
}

async function triggerReplan(query: string) {
  open.value = false;
  await store.submitIntentOrchestration(query, false);
}
</script>

<template>
  <!-- 位于左下角（借鉴 TripStar 伴游问答位置，不遮挡右侧滚动条与内容操作） -->
  <div class="fixed bottom-6 left-6 z-40">
    <!-- 展开的暖纸伴随问答浮层 -->
    <div
      v-if="open"
      data-testid="floating-ai-chat"
      class="mb-3 flex h-[460px] w-[376px] max-w-[calc(100vw-3rem)] flex-col overflow-hidden rounded-3xl border border-[#DFD9CC] bg-[#FDFCF9] text-[#161614] shadow-[0_24px_64px_rgba(22,22,20,0.16)]"
    >
      <div class="flex items-center justify-between border-b border-[#EAE5DA] bg-[#F6F4EF] px-5 py-3.5">
        <div>
          <div class="font-editorial text-sm font-semibold text-[#161614]">
            随身伴游问答
          </div>
          <div class="text-[11px] text-[#888278]">
            已载入当前天气、地铁、预算与公司上下文
          </div>
        </div>
        <button
          type="button"
          class="rounded-full p-1 text-[#534F49] hover:bg-[#EAE5DA] cursor-pointer"
          @click="open = false"
        >
          <X class="h-4 w-4" />
        </button>
      </div>

      <div class="flex-1 space-y-3 overflow-y-auto p-4 text-xs">
        <div v-if="history.length === 0" class="space-y-3">
          <p class="leading-6 text-[#534F49]">
            关于这次行程的任何细节都可以直接问我，我会结合你当前的方案直接答复，不会重刷页面：
          </p>
          <div class="space-y-1.5">
            <button
              v-for="q in quickQuestions"
              :key="q"
              type="button"
              class="block w-full rounded-xl border border-[#E4DFD4] bg-[#F6F4EF] px-3 py-2 text-left text-xs text-[#35332F] transition hover:border-[#194A3E] hover:text-[#194A3E] cursor-pointer"
              @click="send(q)"
            >
              {{ q }}
            </button>
          </div>
        </div>

        <div
          v-for="(msg, i) in history"
          :key="i"
          class="flex flex-col gap-1.5"
          :class="msg.role === 'user' ? 'items-end' : 'items-start'"
        >
          <div
            class="max-w-[86%] rounded-2xl px-3.5 py-2.5 leading-6 whitespace-pre-line"
            :class="
              msg.role === 'user'
                ? 'bg-[#194A3E] text-white'
                : 'border border-[#EAE5DA] bg-[#F6F4EF] text-[#161614]'
            "
          >
            {{ msg.content }}
          </div>

          <button
            v-if="msg.suggestReplan && msg.originalQuery"
            type="button"
            class="inline-flex items-center gap-1 rounded-full border border-[#194A3E]/30 bg-[#E9F1EE] px-3 py-1 text-[11px] font-medium text-[#194A3E] hover:bg-[#dcebe5] cursor-pointer"
            @click="triggerReplan(msg.originalQuery)"
          >
            <RefreshCw class="h-3 w-3" />
            按这句话重新生成整份行程
          </button>
        </div>

        <div v-if="sending" class="flex items-center gap-2 text-[#888278]">
          <Loader2 class="h-3.5 w-3.5 animate-spin text-[#194A3E]" />
          正在结合当前行程思考…
        </div>
      </div>

      <div class="border-t border-[#EAE5DA] bg-[#F6F4EF]/70 p-3">
        <div class="flex items-center gap-2 rounded-full border border-[#D8D2C5] bg-white px-3.5 py-1.5">
          <input
            v-model="input"
            type="text"
            placeholder="追问行程细节，或说“改成周日”…"
            class="flex-1 bg-transparent text-xs text-[#161614] placeholder:text-[#A09A90] focus:outline-none"
            @keydown.enter.prevent="send()"
          />
          <button
            type="button"
            :disabled="sending || !input.trim()"
            class="btn-pine flex h-7 w-7 items-center justify-center rounded-full disabled:opacity-35 cursor-pointer"
            @click="send()"
          >
            <Send class="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </div>

    <!-- 克制高级墨色胶囊触发器（告别廉价彩虹霓虹球） -->
    <button
      data-testid="floating-ai-orb"
      type="button"
      class="btn-ink inline-flex items-center gap-2 rounded-full px-4 py-2.5 text-xs font-medium shadow-[0_12px_28px_rgba(22,22,20,0.22)] cursor-pointer"
      @click="open = !open"
    >
      <MessageCircle class="h-4 w-4" />
      <span>随身伴游问答</span>
    </button>
  </div>
</template>
