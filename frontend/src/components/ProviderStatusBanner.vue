<script setup lang="ts">
import { computed } from "vue";
import { AlertTriangle } from "lucide-vue-next";
import { usePlanStore } from "../stores/usePlanStore";
import type { ProviderBundle } from "../types/api";
import { PROVIDER_LABEL } from "../utils/labels";

const store = usePlanStore();

const props = defineProps<{
  providers: ProviderBundle;
  coverage: "complete" | "partial" | "none";
  status: "ok" | "partial";
}>();

const alerts = computed(() => {
  const list: { key: string; name: string; state: string; detail: string }[] = [];
  if (props.providers.llm === "degraded" || props.providers.llm === "unavailable") {
    list.push({
      key: "llm",
      name: "智能提取",
      state: PROVIDER_LABEL[props.providers.llm],
      detail: "已平滑切换本地核验规则，政策与避坑判断保持可用。",
    });
  }
  if (props.providers.route === "unavailable" || props.providers.route === "degraded") {
    list.push({
      key: "route",
      name: "路线估算",
      state: PROVIDER_LABEL[props.providers.route],
      detail: "外部路况暂不可用，请结合地铁线路图与现场标识核对。",
    });
  }
  const hasLiveWeather =
    store.weatherSnapshot?.temperature_2m !== null &&
    store.weatherSnapshot?.temperature_2m !== undefined;
  if (
    !hasLiveWeather &&
    (props.providers.weather === "unavailable" || props.providers.weather === "degraded")
  ) {
    list.push({
      key: "weather",
      name: "天气服务",
      state: PROVIDER_LABEL[props.providers.weather],
      detail: "天气暂未刷新，已提供基础分层穿搭建议。",
    });
  }
  return list;
});
</script>

<template>
  <div
    v-if="alerts.length > 0"
    data-testid="provider-banner"
    class="flex items-start gap-2.5 border-l-2 border-[#B36B19] bg-[#FDF4E7] px-4 py-3 text-xs text-[#6F410D]"
  >
    <AlertTriangle class="mt-0.5 h-4 w-4 shrink-0 text-[#B36B19]" />
    <div class="space-y-1">
      <div class="font-semibold">部分外部数据源暂不可用（已启用本地确定性兜底）</div>
      <div v-for="item in alerts" :key="item.key">
        <strong>{{ item.name }}（{{ item.state }}）：</strong>{{ item.detail }}
      </div>
    </div>
  </div>
</template>
