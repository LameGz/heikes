<script setup lang="ts">
import { ref } from "vue";
import { X, Send, Copy, Check, Calendar, AlertCircle } from "lucide-vue-next";
import { usePlanStore } from "../stores/usePlanStore";
import { apiClient, ApiClientError } from "../api/client";

const store = usePlanStore();

const channel = ref<"feishu" | "wecom">("feishu");
const webhookUrl = ref("");
const pushing = ref(false);
const pushResult = ref<string | null>(null);
const pushError = ref<string | null>(null);
const copied = ref(false);

async function copyMarkdownCard() {
  if (!store.planRef) return;
  pushError.value = null;
  try {
    const res = await apiClient.pushPlan({
      plan_ref: store.planRef,
      channel: "markdown_preview",
      webhook_url: null,
    });
    await navigator.clipboard.writeText(res.markdown_card);
    copied.value = true;
    pushResult.value = "已复制微信 / 飞书卡片文案到剪贴板。";
    window.setTimeout(() => (copied.value = false), 2200);
  } catch (e) {
    pushError.value = e instanceof ApiClientError ? e.message : "生成卡片文案失败";
  }
}

async function downloadIcs() {
  if (!store.planRef) return;
  pushError.value = null;
  try {
    const res = await apiClient.pushPlan({
      plan_ref: store.planRef,
      channel: "markdown_preview",
      webhook_url: null,
    });
    const blob = new Blob([res.ics_content], {
      type: "text/calendar;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `fumian-nanjing-${store.eventDate}.ics`;
    a.click();
    URL.revokeObjectURL(url);
    pushResult.value = "已下载系统日历文件 (.ics)，双击即可导入手机日程提醒。";
  } catch (e) {
    pushError.value = e instanceof ApiClientError ? e.message : "导出日历失败";
  }
}

async function pushToWebhook() {
  if (!store.planRef) return;
  pushError.value = null;
  pushResult.value = null;
  if (!webhookUrl.value.trim()) {
    pushError.value = "请先填入飞书或企业微信群机器人的 Webhook URL。";
    return;
  }
  pushing.value = true;
  try {
    const res = await apiClient.pushPlan({
      plan_ref: store.planRef,
      channel: channel.value,
      webhook_url: webhookUrl.value.trim(),
    });
    if (res.delivered) {
      pushResult.value = res.message || "已成功推送到群机器人。";
    } else {
      pushError.value = res.message || "推送未送达，请检查 Webhook 地址。";
    }
  } catch (e) {
    pushError.value = e instanceof ApiClientError ? e.message : "推送失败";
  } finally {
    pushing.value = false;
  }
}
</script>

<template>
  <Teleport to="body">
    <div
      v-if="store.showPushModal"
      class="fixed inset-0 z-50 flex items-center justify-center bg-[#161614]/35 p-4 backdrop-blur-[2px]"
      @click.self="store.showPushModal = false"
    >
      <div
        data-testid="push-modal"
        class="editorial-sheet w-full max-w-md bg-[#F6F4EF] p-6 text-[#161614]"
      >
        <div class="flex items-center justify-between border-b border-[#E4DFD4] pb-4">
          <div>
            <h3 class="font-editorial text-lg font-semibold text-[#161614]">推送与导出行程</h3>
            <p class="text-xs text-[#888278]">复制发微信、导入手机日历，或推送至飞书 / 企微群</p>
          </div>
          <button
            type="button"
            class="rounded-full p-1 text-[#534F49] hover:bg-[#EFECE4] cursor-pointer"
            @click="store.showPushModal = false"
          >
            <X class="h-5 w-5" />
          </button>
        </div>

        <div class="mt-5 space-y-5">
          <div class="grid grid-cols-2 gap-3">
            <button
              data-testid="push-copy-md"
              type="button"
              class="btn-stone flex items-center justify-center gap-1.5 rounded-full bg-white px-3 py-2.5 text-xs font-medium cursor-pointer"
              @click="copyMarkdownCard()"
            >
              <Check v-if="copied" class="h-4 w-4 text-[#1D6A4A]" />
              <Copy v-else class="h-4 w-4 text-[#194A3E]" />
              {{ copied ? "已复制" : "复制卡片文案" }}
            </button>
            <button
              data-testid="push-download-ics"
              type="button"
              class="btn-stone flex items-center justify-center gap-1.5 rounded-full bg-white px-3 py-2.5 text-xs font-medium cursor-pointer"
              @click="downloadIcs()"
            >
              <Calendar class="h-4 w-4 text-[#194A3E]" />
              导出日历 (.ics)
            </button>
          </div>

          <div class="space-y-3 border-t border-[#E4DFD4] pt-4">
            <div class="flex items-center justify-between">
              <span class="text-xs font-semibold text-[#161614]">推送到群机器人</span>
              <div class="flex gap-1.5 text-xs">
                <button
                  type="button"
                  class="rounded-full px-3 py-1 font-medium cursor-pointer"
                  :class="
                    channel === 'feishu'
                      ? 'bg-[#194A3E] text-white'
                      : 'border border-[#E4DFD4] bg-white text-[#534F49]'
                  "
                  @click="channel = 'feishu'"
                >
                  飞书
                </button>
                <button
                  type="button"
                  class="rounded-full px-3 py-1 font-medium cursor-pointer"
                  :class="
                    channel === 'wecom'
                      ? 'bg-[#194A3E] text-white'
                      : 'border border-[#E4DFD4] bg-white text-[#534F49]'
                  "
                  @click="channel = 'wecom'"
                >
                  企微
                </button>
              </div>
            </div>

            <input
              data-testid="push-webhook-input"
              v-model="webhookUrl"
              type="url"
              :placeholder="
                channel === 'feishu'
                  ? 'https://open.feishu.cn/open-apis/bot/v2/hook/...'
                  : 'https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=...'
              "
              class="editorial-input w-full rounded-xl px-3.5 py-2.5 text-xs"
            />

            <button
              data-testid="push-send-btn"
              type="button"
              :disabled="pushing"
              class="btn-pine flex w-full items-center justify-center gap-1.5 rounded-full py-2.5 text-xs font-medium disabled:opacity-55 cursor-pointer"
              @click="pushToWebhook()"
            >
              <Send class="h-3.5 w-3.5" />
              {{ pushing ? "正在推送…" : "立即推送" }}
            </button>
          </div>

          <div v-if="pushError" class="flex items-center gap-2 text-xs text-[#B63A35]">
            <AlertCircle class="h-4 w-4 shrink-0" />
            <span>{{ pushError }}</span>
          </div>

          <div v-if="pushResult" class="text-xs font-medium text-[#1D6A4A]">
            {{ pushResult }}
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>
