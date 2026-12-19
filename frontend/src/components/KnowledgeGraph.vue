<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import * as echarts from "echarts";
import { Network, RotateCcw } from "lucide-vue-next";
import { usePlanStore } from "../stores/usePlanStore";
import { FACT_LABEL, FIT_LABEL, PURPOSE_LABEL, formatReason } from "../utils/labels";

const props = defineProps<{
  visible: boolean;
}>();

const store = usePlanStore();
const chartEl = ref<HTMLElement | null>(null);
let chart: echarts.ECharts | null = null;

interface KgNode {
  id: string;
  name: string;
  category: number;
  symbolSize: number;
  value: string;
  claimId?: string;
  itemStyle?: { color: string; shadowBlur?: number; shadowColor?: string };
}

interface KgEdge {
  source: string;
  target: string;
  label?: { show?: boolean; formatter?: string; fontSize?: number; color?: string };
}

const CATEGORIES = [
  { name: "核心任务", itemStyle: { color: "#38bdf8" } },
  { name: "三阶段节点", itemStyle: { color: "#818cf8" } },
  { name: "官方政策依据", itemStyle: { color: "#14b8a6" } },
  { name: "经验核验·绿", itemStyle: { color: "#22c55e" } },
  { name: "经验核验·黄", itemStyle: { color: "#f59e0b" } },
  { name: "风险/冲突·红", itemStyle: { color: "#ef4444" } },
  { name: "交通/气象/周边", itemStyle: { color: "#a78bfa" } },
];

/**
 * 纯函数将当前赴面计划、政策证据、断言核验、接驳与实时天气编译为 ECharts 关系图谱
 */
const graphModel = computed(() => {
  const nodes: KgNode[] = [];
  const edges: KgEdge[] = [];
  const seen = new Set<string>();

  const addNode = (node: KgNode) => {
    if (seen.has(node.id)) return;
    seen.add(node.id);
    nodes.push(node);
  };
  const addEdge = (source: string, target: string, text: string) => {
    edges.push({
      source,
      target,
      label: { show: true, formatter: text, fontSize: 10, color: "#94a3b8" },
    });
  };

  const rootId = "root_visit";
  const purposeText = PURPOSE_LABEL[store.purpose];
  addNode({
    id: rootId,
    name: `赴面·南京\n(${purposeText}·云密城)`,
    category: 0,
    symbolSize: 66,
    value: `目的：${purposeText} | 日期：${store.eventDate} ${store.eventTime} | 出发：${store.arrivalHub} | 规则库：${store.rulesetVersion}`,
    itemStyle: { color: "#0ea5e9", shadowBlur: 18, shadowColor: "rgba(14,165,233,0.45)" },
  });

  // 三阶段节点
  const stageMeta = [
    { id: "st_before", name: "出发前", desc: "资格初筛 · 避坑核验 · 物资准备" },
    { id: "st_arrival", name: "抵达南京", desc: "南京南站首站服务 · 住宿区域比选" },
    { id: "st_day", name: `${purposeText}当天`, desc: "接驳时段校验 · 穿搭 · 园区入口" },
  ];
  for (const s of stageMeta) {
    addNode({ id: s.id, name: s.name, category: 1, symbolSize: 42, value: s.desc });
    addEdge(rootId, s.id, "阶段");
  }

  // 官方政策证据节点
  const sourcesDict = store.catalog?.sources ?? {};
  const coreEvidence = ["N", "OLD", "E", "T", "S"];
  for (const code of coreEvidence) {
    const src = sourcesDict[code];
    if (!src) continue;
    const pid = `pol_${code}`;
    const shortName =
      code === "N"
        ? "宁青驿站\n跨站折算政策"
        : code === "E"
          ? "2025停止原\n1000元补贴"
          : code === "OLD"
            ? "2024历史\n面试补贴"
            : code === "T"
              ? "软件谷免费\n接驳专线"
              : "南京南站\n青年之家首站";
    addNode({
      id: pid,
      name: shortName,
      category: 2,
      symbolSize: 38,
      value: `${src.title}（发布：${src.published_on ?? "—"}）`,
    });
    const parentStage =
      code === "T" ? "st_day" : code === "S" ? "st_arrival" : "st_before";
    addEdge(parentStage, pid, "官方依据");
  }

  // 断言核验节点（按红/黄/绿精准着色，并连向对应官方证据！）
  for (const pair of store.claimPairs) {
    const v = pair.verdict;
    const light = v?.light ?? "yellow";
    const cat = light === "green" ? 3 : light === "yellow" ? 4 : 5;
    const shortQuote =
      pair.claim.quote.length > 10
        ? `${pair.claim.quote.slice(0, 10)}…`
        : pair.claim.quote;
    const cid = `claim_${pair.claimId}`;
    addNode({
      id: cid,
      name: `${pair.claimId}\n${shortQuote}`,
      category: cat,
      symbolSize: light === "red" ? 36 : 32,
      claimId: pair.claimId,
      value: `原文：“${pair.claim.quote}”\n事实：${v ? FACT_LABEL[v.fact] : "—"}\n适用：${v ? FIT_LABEL[v.fit] : "—"}\n原因：${v ? v.reasons.map(formatReason).join("；") : "—"}`,
    });

    if (v && v.evidence.length > 0) {
      let linked = false;
      for (const ev of v.evidence) {
        if (seen.has(`pol_${ev}`)) {
          addEdge(`pol_${ev}`, cid, v.light === "red" ? "核验冲突/不适用" : "依据支撑");
          linked = true;
        }
      }
      if (!linked) {
        addEdge("st_before", cid, "经验核验");
      }
    } else {
      addEdge("st_before", cid, v?.ad !== "none" ? "广告拦截" : "经验核验");
    }
  }

  // 实时气象与周边实惠节点
  if (store.weatherSnapshot && store.weatherSnapshot.temperature_2m !== null) {
    addNode({
      id: "node_weather",
      name: `实时气象\n${store.weatherSnapshot.temperature_2m}°C`,
      category: 6,
      symbolSize: 34,
      value: `南京软件谷：${store.weatherSnapshot.description ?? ""} | 气温 ${store.weatherSnapshot.temperature_2m}°C | 体感 ${store.weatherSnapshot.apparent_temperature ?? "—"}°C | 降水概率 ${store.weatherSnapshot.precipitation_probability ?? "—"}%`,
    });
    addEdge("st_day", "node_weather", "穿搭联动");
  }

  if (store.localHighlights) {
    for (const [idx, food] of store.localHighlights.food.slice(0, 2).entries()) {
      const fid = `node_food_${idx}`;
      addNode({
        id: fid,
        name: `周边简餐 ${idx + 1}`,
        category: 6,
        symbolSize: 28,
        value: food,
      });
      addEdge("st_day", fid, "实惠餐饮");
    }
    for (const [idx, area] of store.localHighlights.lodging.slice(0, 2).entries()) {
      const lid = `node_lodge_${idx}`;
      addNode({
        id: lid,
        name: `落脚区域 ${idx + 1}`,
        category: 6,
        symbolSize: 28,
        value: area,
      });
      addEdge("st_arrival", lid, "住宿比选");
    }
  }

  return { nodes, edges };
});

function renderChart() {
  if (!chartEl.value || !props.visible) return;
  if (!chart) {
    chart = echarts.init(chartEl.value);
    chart.on("click", (params: unknown) => {
      const p = params as { data?: KgNode };
      if (p?.data?.claimId) {
        store.openEvidenceByClaim(p.data.claimId);
      }
    });
  }

  const { nodes, edges } = graphModel.value;
  chart.setOption({
    backgroundColor: "transparent",
    tooltip: {
      trigger: "item",
      backgroundColor: "rgba(15, 23, 42, 0.94)",
      borderColor: "rgba(148, 163, 184, 0.25)",
      textStyle: { color: "#f8fafc", fontSize: 12 },
      formatter: (params: unknown) => {
        const p = params as { dataType?: string; data?: KgNode & { label?: { formatter?: string } } };
        if (p.dataType === "node" && p.data) {
          const tip = (p.data.value || "").replace(/\n/g, "<br/>");
          const hint = p.data.claimId
            ? `<div style="margin-top:6px;color:#38bdf8;font-size:11px;">点击节点打开官方证据详情抽屉 →</div>`
            : "";
          return `<div style="max-width:300px;white-space:normal;"><strong style="font-size:13px;">${p.data.name.replace(/\n/g, " ")}</strong><div style="margin-top:4px;color:#cbd5e1;line-height:1.5;">${tip}</div>${hint}</div>`;
        }
        return "";
      },
    },
    legend: [
      {
        data: CATEGORIES.map((c) => c.name),
        bottom: 6,
        textStyle: { color: "#cbd5e1", fontSize: 11 },
        itemWidth: 10,
        itemHeight: 10,
      },
    ],
    series: [
      {
        type: "graph",
        layout: "force",
        roam: true,
        draggable: true,
        categories: CATEGORIES,
        data: nodes,
        links: edges,
        emphasis: {
          focus: "adjacency",
          lineStyle: { width: 3 },
        },
        label: {
          show: true,
          position: "inside",
          color: "#ffffff",
          fontSize: 10,
          lineHeight: 13,
          fontWeight: 600,
        },
        edgeSymbol: ["none", "arrow"],
        edgeSymbolSize: [4, 7],
        lineStyle: {
          color: "rgba(148, 163, 184, 0.45)",
          width: 1.5,
          curveness: 0.14,
        },
        force: {
          repulsion: 360,
          edgeLength: [80, 140],
          gravity: 0.08,
        },
      },
    ],
  });
  chart.resize();
}

function resetView() {
  chart?.dispatchAction({ type: "restore" });
  renderChart();
}

const onResize = () => chart?.resize();

onMounted(() => {
  window.addEventListener("resize", onResize);
  if (props.visible) {
    void nextTick(renderChart);
  }
});

onUnmounted(() => {
  window.removeEventListener("resize", onResize);
  chart?.dispose();
  chart = null;
});

watch(
  () => [props.visible, graphModel.value],
  async () => {
    if (props.visible) {
      await nextTick();
      renderChart();
    }
  }
);
</script>

<template>
  <section
    data-testid="knowledge-graph-panel"
    class="glass-panel rounded-3xl p-5"
  >
    <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
      <div class="flex items-center gap-2.5">
        <span class="flex h-8 w-8 items-center justify-center rounded-xl bg-sky-500/20 text-sky-300">
          <Network class="h-4 w-4" />
        </span>
        <div>
          <h3 class="text-sm font-bold text-white">
            ECharts 赴面决策与政策核验知识图谱
          </h3>
          <p class="text-xs text-slate-400">
            可拖拽、滚轮缩放、悬停高亮邻接证据链；点击任意红/黄/绿经验节点直达官方依据抽屉
          </p>
        </div>
      </div>

      <button
        type="button"
        class="inline-flex items-center gap-1.5 rounded-xl border border-white/15 bg-white/5 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-white/10 cursor-pointer"
        @click="resetView"
      >
        <RotateCcw class="h-3.5 w-3.5" />
        重置视角
      </button>
    </div>

    <div
      ref="chartEl"
      class="h-[480px] w-full rounded-2xl border border-white/10 bg-[#0b1220]/80"
    />
  </section>
</template>
