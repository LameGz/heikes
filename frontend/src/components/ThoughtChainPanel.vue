<script setup lang="ts">
import {
  GitBranch,
  CheckCircle2,
  AlertTriangle,
  CloudSun,
  MapPin,
  Landmark,
  MessageSquareText,
  Cpu,
} from "lucide-vue-next";
import type { RoutingStep } from "../types/api";

defineProps<{
  steps: RoutingStep[];
  loading?: boolean;
}>();

function iconFor(step: string) {
  if (step.includes("weather")) return CloudSun;
  if (step.includes("map") || step.includes("shuttle") || step.includes("transit")) return MapPin;
  if (step.includes("policy") || step.includes("hotel")) return Landmark;
  if (step.includes("community") || step.includes("xhs")) return MessageSquareText;
  return Cpu;
}
</script>

<template>
  <section
    data-testid="thought-chain"
    class="glass-panel rounded-3xl p-5"
  >
    <div class="mb-3.5 flex flex-wrap items-center justify-between gap-2">
      <div class="flex items-center gap-2.5">
        <span class="flex h-8 w-8 items-center justify-center rounded-xl bg-sky-500/20 text-sky-300">
          <GitBranch class="h-4 w-4" />
        </span>
        <div>
          <h3 class="text-sm font-bold text-white">
            AI 意图路由与多 MCP 协同轨迹（ThoughtChain）
          </h3>
          <p class="text-[11px] text-slate-400">
            对话意图自动路由至政策、实时温度、地理交通与小红书/牛客经验工具，所有裁定由确定性引擎把关
          </p>
        </div>
      </div>

      <span
        class="rounded-full px-3 py-0.5 text-[11px] font-semibold tabular-nums"
        :class="
          loading
            ? 'border border-sky-400/40 bg-sky-500/20 text-sky-200'
            : 'border border-white/15 bg-white/5 text-slate-300'
        "
      >
        {{ loading ? "多路编排中…" : `已完成 ${steps.length} 路工具协同` }}
      </span>
    </div>

    <div class="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-5">
      <div
        v-for="item in steps"
        :key="item.step"
        :data-testid="`route-step-${item.step}`"
        class="glass-inset flex flex-col justify-between rounded-2xl p-3.5"
      >
        <div>
          <div class="flex items-center justify-between gap-1.5">
            <span class="inline-flex items-center gap-1.5 text-xs font-bold text-white">
              <component :is="iconFor(item.step)" class="h-3.5 w-3.5 shrink-0 text-sky-400" />
              <span class="truncate">{{ item.label }}</span>
            </span>
            <CheckCircle2
              v-if="item.status === 'ok'"
              class="h-3.5 w-3.5 shrink-0 text-emerald-400"
            />
            <AlertTriangle
              v-else
              class="h-3.5 w-3.5 shrink-0 text-amber-400"
            />
          </div>

          <div class="mt-2 flex items-center justify-between text-[10px] text-slate-400 tabular-nums">
            <span
              class="rounded px-1.5 py-0.5"
              :class="
                item.status === 'ok'
                  ? 'bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-400/25'
                  : 'bg-amber-500/15 text-amber-300 ring-1 ring-amber-400/25'
              "
            >
              {{ item.status === "ok" ? "已连通" : item.status === "degraded" ? "本地降级" : item.status }}
            </span>
            <span>{{ item.duration_ms }}ms</span>
          </div>

          <p class="mt-2 text-[11px] leading-4 text-slate-300">
            {{ item.detail }}
          </p>
        </div>
      </div>
    </div>
  </section>
</template>
