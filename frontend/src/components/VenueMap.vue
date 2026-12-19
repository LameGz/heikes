<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { MapPin, RefreshCw, Bus, TrainFront } from "lucide-vue-next";
import { usePlanStore } from "../stores/usePlanStore";

const props = defineProps<{
  visible: boolean;
}>();

const store = usePlanStore();
const mapEl = ref<HTMLElement | null>(null);
let map: L.Map | null = null;
let layerGroup: L.LayerGroup | null = null;

interface PoiNode {
  id: string;
  name: string;
  role: string;
  lat: number;
  lng: number;
  color: string;
  desc: string;
}

const NANJING_POIS: PoiNode[] = [
  {
    id: "nanjing_south",
    name: "南京南站 · 青年之家首站",
    role: "抵达枢纽",
    lat: 31.9688,
    lng: 118.7979,
    color: "#38bdf8",
    desc: "高铁抵达首站：青年之家服务中心、政策导览、智能行李寄存（现场确认空位）。",
  },
  {
    id: "tianlongsi",
    name: "天隆寺地铁站 3 号口（菩提路）",
    role: "接驳上车 / 住宿比选区",
    lat: 31.9818,
    lng: 118.7654,
    color: "#f59e0b",
    desc: "地铁 1 号线可达；软件谷 AI·镜界免费接驳专线工作日高峰（07:30–09:30 / 17:30–19:30）上车点，周边酒店餐饮密集。",
  },
  {
    id: "yunmilu_north",
    name: "云密路北（接驳下车点）",
    role: "接驳下车点",
    lat: 31.9801,
    lng: 118.7582,
    color: "#22c55e",
    desc: "软件谷接驳专线就近下车点，下车步行约 3–5 分钟进入云密城核心区。",
  },
  {
    id: "yunmicheng",
    name: "中国（南京）软件谷 · 云密城",
    role: "核心目的地",
    lat: 31.9788,
    lng: 118.7568,
    color: "#ef4444",
    desc: "面试 / 考试 / 会议目的地；首次到访请提前向邀请方确认具体楼栋并预留访客换证时间。",
  },
];

const shuttleActive = computed(() => {
  const travel = store.cards?.interview_day.travel ?? [];
  return travel.some((c) => c.code === "SHUTTLE_CANDIDATE");
});

function createDotIcon(color: string, label: string) {
  return L.divIcon({
    className: "fumian-map-marker",
    html: `<div style="display:flex;align-items:center;gap:6px;white-space:nowrap;">
      <span style="width:14px;height:14px;border-radius:9999px;background:${color};border:2.5px solid #ffffff;box-shadow:0 0 12px ${color};display:inline-block;"></span>
      <span style="background:rgba(15,23,42,0.9);color:#f8fafc;padding:2px 8px;border-radius:8px;font-size:11px;font-weight:600;border:1px solid rgba(255,255,255,0.18);box-shadow:0 4px 12px rgba(0,0,0,0.35);">${label}</span>
    </div>`,
    iconSize: [14, 14],
    iconAnchor: [7, 7],
  });
}

function drawLayers() {
  if (!map || !layerGroup) return;
  layerGroup.clearLayers();

  const bounds: L.LatLngTuple[] = [];

  for (const poi of NANJING_POIS) {
    const pos: L.LatLngTuple = [poi.lat, poi.lng];
    bounds.push(pos);
    L.marker(pos, { icon: createDotIcon(poi.color, poi.name) })
      .bindPopup(
        `<div style="min-width:200px;font-family:sans-serif;">
          <div style="font-size:11px;color:#0f5c5c;font-weight:700;">${poi.role}</div>
          <div style="font-size:14px;font-weight:700;margin:2px 0 4px;">${poi.name}</div>
          <div style="font-size:12px;color:#334155;line-height:1.5;">${poi.desc}</div>
        </div>`
      )
      .addTo(layerGroup);
  }

  // 主干路线：南京南站 -> 天隆寺地铁站（地铁/常规交通）
  L.polyline(
    [
      [31.9688, 118.7979],
      [31.9818, 118.7654],
    ],
    {
      color: "#38bdf8",
      weight: 4,
      opacity: 0.85,
      dashArray: "8 6",
    }
  )
    .bindTooltip("南京南站 → 天隆寺（地铁/常规交通）", { sticky: true })
    .addTo(layerGroup);

  // 最后一公里：根据接驳实时适用状态动态切换实线（绿）/ 虚线（琥珀）
  if (shuttleActive.value) {
    L.polyline(
      [
        [31.9818, 118.7654],
        [31.9801, 118.7582],
        [31.9788, 118.7568],
      ],
      {
        color: "#22c55e",
        weight: 5,
        opacity: 0.95,
      }
    )
      .bindTooltip("🟢 软件谷 AI·镜界免费接驳专线（当前时段适用）", { sticky: true })
      .addTo(layerGroup);
  } else {
    L.polyline(
      [
        [31.9818, 118.7654],
        [31.9788, 118.7568],
      ],
      {
        color: "#f59e0b",
        weight: 4,
        opacity: 0.9,
        dashArray: "6 6",
      }
    )
      .bindTooltip("🟡 非接驳工作日高峰 · 建议常规公交/步行/网约车", { sticky: true })
      .addTo(layerGroup);
  }

  map.fitBounds(bounds, { padding: [46, 46] });
}

function initMap() {
  if (!mapEl.value || !props.visible) return;
  if (!map) {
    map = L.map(mapEl.value, {
      center: [31.9765, 118.775],
      zoom: 14,
      zoomControl: true,
    });
    // 使用免 Key 高清地图瓦片（国内网络极快的高德标准矢量瓦片，带 OSM 兜底）
    L.tileLayer(
      "https://webrd0{s}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}",
      {
        subdomains: ["1", "2", "3", "4"],
        maxZoom: 18,
        attribution: "地图底图 © 高德",
      }
    ).addTo(map);
    layerGroup = L.layerGroup().addTo(map);
  }
  drawLayers();
  setTimeout(() => map?.invalidateSize(), 80);
}

onMounted(() => {
  if (props.visible) void nextTick(initMap);
});

onUnmounted(() => {
  map?.remove();
  map = null;
  layerGroup = null;
});

watch(
  () => [props.visible, shuttleActive.value, store.revision],
  async () => {
    if (props.visible) {
      await nextTick();
      initMap();
    }
  }
);
</script>

<template>
  <section
    data-testid="venue-map-panel"
    class="glass-panel rounded-3xl p-5"
  >
    <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
      <div class="flex items-center gap-2.5">
        <span class="flex h-8 w-8 items-center justify-center rounded-xl bg-emerald-500/20 text-emerald-300">
          <MapPin class="h-4 w-4" />
        </span>
        <div>
          <h3 class="text-sm font-bold text-white">
            南京软件谷动态落脚路线图（随日期与接驳时段实时切换）
          </h3>
          <p class="text-xs text-slate-400">
            点击地图标记查看南京南站青年之家、天隆寺接驳点、云密路北与云密城详情
          </p>
        </div>
      </div>

      <div class="flex items-center gap-2">
        <span
          class="inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold"
          :class="
            shuttleActive
              ? 'bg-emerald-500/20 text-emerald-300 ring-1 ring-emerald-400/30'
              : 'bg-amber-500/20 text-amber-300 ring-1 ring-amber-400/30'
          "
        >
          <Bus v-if="shuttleActive" class="h-3.5 w-3.5" />
          <TrainFront v-else class="h-3.5 w-3.5" />
          {{ shuttleActive ? "绿实线：软件谷免费接驳适用" : "琥珀虚线：非接驳时段·常规公交" }}
        </span>

        <button
          type="button"
          class="inline-flex items-center gap-1 rounded-xl border border-white/15 bg-white/5 px-2.5 py-1 text-xs text-slate-200 hover:bg-white/10 cursor-pointer"
          @click="initMap"
        >
          <RefreshCw class="h-3.5 w-3.5" />
          居中
        </button>
      </div>
    </div>

    <div
      ref="mapEl"
      class="h-[460px] w-full overflow-hidden rounded-2xl border border-white/15"
    />
  </section>
</template>
