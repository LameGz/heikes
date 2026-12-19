<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { Bus, Footprints, Map as MapIcon, GitCommitHorizontal } from "lucide-vue-next";
import { usePlanStore } from "../stores/usePlanStore";
import type { RoutePlan, RouteStation } from "../types/api";

const props = defineProps<{
  visible: boolean;
}>();

const store = usePlanStore();
const viewMode = ref<"schematic" | "map">("schematic");
const selectedStationId = ref<string>("tianlongsi");
const mapEl = ref<HTMLElement | null>(null);
let map: L.Map | null = null;
let layerGroup: L.LayerGroup | null = null;

const shuttleActive = computed(() => {
  if (store.routePlan) return store.routePlan.shuttle_active;
  const travel = store.cards?.interview_day.travel ?? [];
  return travel.some((c) => c.code === "SHUTTLE_CANDIDATE");
});

const cityUnsupported = computed(
  () => store.parsedIntent?.city_supported === false
);

const activeRoute = computed<RoutePlan>(() => {
  if (store.routePlan && (store.routePlan.stations.length > 0 || cityUnsupported.value)) {
    return store.routePlan;
  }
  const active = shuttleActive.value;
  return {
    origin_hub: store.arrivalHub || "南京南站",
    destination: "软件谷 · 云密城",
    total_distance_km: 6.8,
    service_radius_km: 8.0,
    estimated_minutes: active ? 24 : 32,
    estimated_fare_cny: 2,
    shuttle_active: active,
    shuttle_status_label: active
      ? "工作日早晚高峰 · 免费接驳运行中"
      : "非接驳时段 · 建议步行 / 公交 / 网约车",
    shuttle_window_hint: "工作日 07:30–09:30 / 17:30–19:30（天隆寺3号口 → 云密路北）",
    metro_line: "地铁 1 号线",
    stations: [
      {
        id: "nanjing_south",
        name: "南京南站",
        kind: "hub",
        line: "地铁 1 号线 / 3 号线 / S1 / S3",
        km_from_start: 0.0,
        km_to_dest: 6.8,
        lat: 31.9688,
        lng: 118.7979,
        exit_hint: "高铁出站走北广场站厅进地铁 1 号线，3 站直达天隆寺",
        note: "站内设有「青年之家首站服务中心」与智能行李寄存柜（现场确认空位）",
      },
      {
        id: "huashenmiao",
        name: "花神庙",
        kind: "metro",
        line: "地铁 1 号线",
        km_from_start: 2.1,
        km_to_dest: 4.7,
        lat: 31.9762,
        lng: 118.7865,
        exit_hint: "途经站，无需下车（约 3 分钟）",
        note: "软件谷东侧，周边有性价比经济酒店",
      },
      {
        id: "ruanjiandadao",
        name: "软件大道",
        kind: "metro",
        line: "地铁 1 号线",
        km_from_start: 3.9,
        km_to_dest: 2.9,
        lat: 31.9794,
        lng: 118.7746,
        exit_hint: "途经站，无需下车（约 6 分钟）",
        note: "靠近软件大道核心商务区与餐饮街",
      },
      {
        id: "tianlongsi",
        name: "天隆寺",
        kind: "transfer",
        line: "地铁 1 号线 → 换乘点",
        km_from_start: 5.6,
        km_to_dest: 1.2,
        lat: 31.9818,
        lng: 118.7654,
        exit_hint: "3 号口（菩提路）出站，换乘软件谷免费接驳或步行/骑行 1.2 km",
        note: "酒店与快餐最密集的落脚区，距云密城仅 1.2 公里",
      },
      {
        id: "yunmilu_north",
        name: "云密路北",
        kind: "shuttle_stop",
        line: "软件谷免费接驳专线",
        km_from_start: 6.5,
        km_to_dest: 0.3,
        lat: 31.9801,
        lng: 118.7582,
        exit_hint: active
          ? "接驳下车点，步行约 300 米（4 分钟）到云密城"
          : "当前时段接驳未开行，建议从天隆寺 3 号口步行约 14 分钟或打车约 ¥10",
        note: "试运营仅覆盖工作日早晚高峰",
      },
      {
        id: "yunmicheng",
        name: "云密城",
        kind: "destination",
        line: "目的地",
        km_from_start: 6.8,
        km_to_dest: 0.0,
        lat: 31.9788,
        lng: 118.7568,
        exit_hint: "建议提前 15 分钟到达，向邀请方确认具体楼栋并办理访客登记",
        note: "园区内有公共食堂、平价简餐与咖啡馆",
      },
    ],
    legs: [
      {
        from_name: store.arrivalHub || "南京南站",
        to_name: "天隆寺 3号口",
        mode: "metro",
        distance_km: 5.6,
        duration_min: 14,
        fare_cny: 2,
      },
      {
        from_name: "天隆寺 3号口",
        to_name: "云密城",
        mode: active ? "shuttle" : "walk",
        distance_km: 1.2,
        duration_min: active ? 6 : 14,
        fare_cny: 0,
      },
    ],
  };
});

const selectedStation = computed<RouteStation>(() => {
  const list = activeRoute.value.stations;
  return (
    list.find((s) => s.id === selectedStationId.value) ??
    list.find((s) => s.kind === "transfer") ??
    list[0]
  );
});

function legModeLabel(mode: string): string {
  if (mode === "metro") return activeRoute.value.metro_line || "地铁";
  if (mode === "shuttle") return "软件谷免费接驳专线";
  if (mode === "walk") return "步行 / 公交 / 备用打车";
  return mode;
}

function selectStation(station: RouteStation) {
  selectedStationId.value = station.id;
  if (viewMode.value === "map" && map) {
    map.flyTo([station.lat, station.lng], 15, { duration: 0.45 });
  }
}

function dotHex(kind: string): string {
  if (kind === "destination") return "#B63A35";
  if (kind === "transfer") return "#194A3E";
  if (kind === "shuttle_stop") return shuttleActive.value ? "#1D6A4A" : "#B36B19";
  if (kind === "hub") return "#161614";
  return "#888278";
}

function createMarkerIcon(st: RouteStation, isActive: boolean) {
  const color = dotHex(st.kind);
  const ring = isActive ? `0 0 0 5px rgba(25,74,62,0.22)` : `0 2px 6px rgba(0,0,0,0.2)`;
  return L.divIcon({
    className: "fumian-station-marker",
    html: `<div style="display:flex;align-items:center;gap:6px;white-space:nowrap;">
      <span style="width:12px;height:12px;border-radius:9999px;background:${color};border:2.5px solid #fff;box-shadow:${ring};display:inline-block;"></span>
      <span style="background:#FFFFFF;color:#161614;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600;border:1px solid #DFD9CC;box-shadow:0 2px 8px rgba(22,22,20,0.1);">
        ${st.name} · ${st.km_from_start}km
      </span>
    </div>`,
    iconSize: [12, 12],
    iconAnchor: [6, 6],
  });
}

function drawMap() {
  if (!map || !layerGroup) return;
  layerGroup.clearLayers();
  const stations = activeRoute.value.stations;
  if (stations.length === 0) return;

  const dest = stations[stations.length - 1];
  const bounds: L.LatLngTuple[] = [];

  L.circle([dest.lat, dest.lng], {
    radius: Math.min(activeRoute.value.service_radius_km ?? 8, 10) * 1000,
    color: "#194A3E",
    weight: 1.5,
    dashArray: "6 6",
    fillColor: "#194A3E",
    fillOpacity: 0.05,
  })
    .bindTooltip(`行程覆盖范围：约 ${activeRoute.value.service_radius_km} km 半径`, {
      sticky: true,
    })
    .addTo(layerGroup);

  for (const st of stations) {
    const pt: L.LatLngTuple = [st.lat, st.lng];
    bounds.push(pt);
    const marker = L.marker(pt, {
      icon: createMarkerIcon(st, st.id === selectedStation.value.id),
    });
    marker.on("click", () => {
      selectedStationId.value = st.id;
    });
    marker
      .bindPopup(
        `<div style="min-width:190px;font-family:sans-serif;color:#161614;">
          <div style="font-size:11px;color:#194A3E;font-weight:600;">${st.line} · ${st.km_from_start} km</div>
          <div style="font-size:14px;font-weight:700;margin:2px 0 4px;">${st.name}</div>
          <div style="font-size:12px;color:#534F49;line-height:1.5;">${st.exit_hint}</div>
        </div>`
      )
      .addTo(layerGroup);
  }

  const transferIdx = stations.findIndex((s) => s.kind === "transfer");
  const metroSlice = transferIdx > 0 ? stations.slice(0, transferIdx + 1) : stations.slice(0, -1);
  if (metroSlice.length >= 2) {
    L.polyline(
      metroSlice.map((s) => [s.lat, s.lng] as L.LatLngTuple),
      { color: "#161614", weight: 4, opacity: 0.85 }
    )
      .bindTooltip(`${activeRoute.value.metro_line} · ${metroSlice[metroSlice.length - 1].km_from_start} km`, {
        sticky: true,
      })
      .addTo(layerGroup);
  }

  const lastSlice = transferIdx >= 0 ? stations.slice(transferIdx) : stations.slice(-2);
  if (lastSlice.length >= 2) {
    const lastKm = (
      lastSlice[lastSlice.length - 1].km_from_start - lastSlice[0].km_from_start
    ).toFixed(1);
    L.polyline(
      lastSlice.map((s) => [s.lat, s.lng] as L.LatLngTuple),
      {
        color: shuttleActive.value ? "#1D6A4A" : "#B36B19",
        weight: 4.5,
        opacity: 0.92,
        dashArray: shuttleActive.value ? undefined : "6 6",
      }
    )
      .bindTooltip(
        shuttleActive.value
          ? `免费接驳专线 · ${lastKm} km`
          : `常规公交 / 步行 · ${lastKm} km`,
        { sticky: true }
      )
      .addTo(layerGroup);
  }

  map.fitBounds(bounds, { padding: [44, 44] });
}

function ensureMap() {
  if (!mapEl.value || !props.visible || viewMode.value !== "map") return;
  if (!map) {
    map = L.map(mapEl.value, {
      center: [31.9765, 118.775],
      zoom: 14,
      zoomControl: true,
    });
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
  drawMap();
  setTimeout(() => map?.invalidateSize(), 80);
}

onMounted(() => {
  if (props.visible && viewMode.value === "map") void nextTick(ensureMap);
});

onUnmounted(() => {
  map?.remove();
  map = null;
  layerGroup = null;
});

watch(
  () => [props.visible, viewMode.value, activeRoute.value, selectedStationId.value],
  async () => {
    if (props.visible && viewMode.value === "map") {
      await nextTick();
      ensureMap();
    }
  }
);
</script>

<template>
  <section data-testid="venue-map-panel" class="space-y-9">
    <!-- 外地城市诚实边界态（绝不误导推荐南京天隆寺接驳） -->
    <div
      v-if="cityUnsupported || activeRoute.stations.length === 0"
      data-testid="route-city-unsupported"
      class="space-y-4 border-l-2 border-[#B36B19] bg-[#FDF4E7] px-6 py-6 text-sm text-[#6F410D]"
    >
      <div class="font-editorial text-xl font-semibold text-[#161614]">
        当前本地交通与接驳深度覆盖「南京软件谷 · 云密城」
      </div>
      <p class="leading-7 text-[#534F49]">
        你查询的目的地为「{{ store.parsedIntent?.requested_city ?? activeRoute.destination }}」——为保证零幻觉与准确度，本系统暂不套用南京地铁与接驳数据。请前往「总览」和「经验与公司」查看已为你召回的跨城通用面试经验与实时岗位面经。
      </p>
    </div>

    <template v-else>
    <!-- 顶部行程度量刊头（建筑蓝图级排版） -->
    <div class="flex flex-wrap items-end justify-between gap-6 border-b border-[#E4DFD4] pb-7">
      <div>
        <div class="text-xs font-medium tracking-[0.12em] text-[#194A3E] uppercase">
          {{ activeRoute.origin_hub }} → {{ activeRoute.destination }}
        </div>
        <h2 class="font-editorial mt-1.5 text-2xl font-semibold text-[#161614] sm:text-3xl">
          地铁与接驳路线
        </h2>
      </div>

      <div class="flex flex-wrap items-center gap-7 font-mono-num">
        <div>
          <div class="font-sans text-[11px] text-[#888278]">全程距离</div>
          <div class="mt-0.5 text-2xl font-semibold text-[#161614]">
            {{ activeRoute.total_distance_km }}<span class="ml-0.5 text-xs font-normal text-[#888278]">km</span>
          </div>
        </div>
        <div class="h-8 w-px bg-[#E4DFD4]" />
        <div>
          <div class="font-sans text-[11px] text-[#888278]">覆盖范围</div>
          <div class="mt-0.5 text-2xl font-semibold text-[#161614]">
            {{ activeRoute.service_radius_km }}<span class="ml-0.5 text-xs font-normal text-[#888278]">km圈</span>
          </div>
        </div>
        <div class="h-8 w-px bg-[#E4DFD4]" />
        <div>
          <div class="font-sans text-[11px] text-[#888278]">预计耗时</div>
          <div class="mt-0.5 text-2xl font-semibold text-[#161614]">
            {{ activeRoute.estimated_minutes }}<span class="ml-0.5 text-xs font-normal text-[#888278]">分</span>
          </div>
        </div>
        <div class="h-8 w-px bg-[#E4DFD4]" />
        <div>
          <div class="font-sans text-[11px] text-[#888278]">地铁车费</div>
          <div class="mt-0.5 text-2xl font-semibold text-[#161614]">
            ¥{{ activeRoute.estimated_fare_cny }}
          </div>
        </div>
      </div>
    </div>

    <!-- 接驳状态 + 线路图/地图切换 -->
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div class="flex flex-wrap items-center gap-3 text-xs">
        <span
          class="inline-flex items-center gap-1.5 font-semibold"
          :class="shuttleActive ? 'text-[#1D6A4A]' : 'text-[#B36B19]'"
        >
          <Bus v-if="shuttleActive" class="h-4 w-4" />
          <Footprints v-else class="h-4 w-4" />
          {{ activeRoute.shuttle_status_label }}
        </span>
        <span class="text-[#CEC7B9]">·</span>
        <span class="text-[#888278]">{{ activeRoute.shuttle_window_hint }}</span>
      </div>

      <div class="inline-flex items-center rounded-full border border-[#D8D2C5] bg-white p-0.5 text-xs">
        <button
          type="button"
          class="inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 font-medium transition cursor-pointer"
          :class="
            viewMode === 'schematic'
              ? 'bg-[#194A3E] text-white'
              : 'text-[#534F49] hover:text-[#161614]'
          "
          @click="viewMode = 'schematic'"
        >
          <GitCommitHorizontal class="h-3.5 w-3.5" />
          地铁线路图
        </button>
        <button
          type="button"
          class="inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 font-medium transition cursor-pointer"
          :class="
            viewMode === 'map'
              ? 'bg-[#194A3E] text-white'
              : 'text-[#534F49] hover:text-[#161614]'
          "
          @click="viewMode = 'map'"
        >
          <MapIcon class="h-3.5 w-3.5" />
          实景地图
        </button>
      </div>
    </div>

    <!-- ===== 建筑感地铁交互站点轨 ===== -->
    <div v-show="viewMode === 'schematic'" class="space-y-10">
      <div class="editorial-sheet overflow-x-auto px-6 py-8">
        <div class="relative flex min-w-[640px] items-start justify-between px-4">
          <!-- 贯穿轨道 -->
          <div class="pointer-events-none absolute top-[31px] right-14 left-14 h-[2px] bg-[#D8D2C5]" />

          <button
            v-for="st in activeRoute.stations"
            :key="st.id"
            :data-testid="`metro-station-${st.id}`"
            type="button"
            class="group relative z-10 flex w-28 flex-col items-center text-center transition cursor-pointer"
            @click="selectStation(st)"
          >
            <span
              class="font-mono-num mb-2.5 text-[11px] transition"
              :class="
                selectedStation.id === st.id
                  ? 'font-semibold text-[#194A3E]'
                  : 'text-[#888278] group-hover:text-[#161614]'
              "
            >
              {{ st.km_from_start }} km
            </span>

            <span
              class="flex h-4 w-4 items-center justify-center rounded-full border-2 border-white transition-transform"
              :class="selectedStation.id === st.id ? 'scale-125' : 'group-hover:scale-110'"
              :style="{
                backgroundColor: dotHex(st.kind),
                boxShadow:
                  selectedStation.id === st.id
                    ? '0 0 0 5px rgba(25,74,62,0.18)'
                    : '0 0 0 1px rgba(22,22,20,0.12)',
              }"
            />

            <span
              class="mt-3 text-sm font-semibold transition"
              :class="selectedStation.id === st.id ? 'text-[#161614]' : 'text-[#534F49]'"
            >
              {{ st.name }}
            </span>

            <span class="mt-0.5 text-[11px] text-[#888278]">
              {{
                st.kind === "hub"
                  ? "起点枢纽"
                  : st.kind === "transfer"
                    ? "出站换乘"
                    : st.kind === "shuttle_stop"
                      ? "接驳下车"
                      : st.kind === "destination"
                        ? "目的地"
                        : "途经站"
              }}
            </span>
          </button>
        </div>
      </div>

      <!-- 选中站点的无框杂志详情 + 分段行程 -->
      <div class="grid gap-10 md:grid-cols-12">
        <div class="space-y-3 md:col-span-7">
          <div class="flex flex-wrap items-baseline gap-3">
            <h3 class="font-editorial text-xl font-semibold text-[#161614]">
              {{ selectedStation.name }}
            </h3>
            <span class="text-xs font-medium text-[#194A3E]">{{ selectedStation.line }}</span>
          </div>

          <div class="font-mono-num flex flex-wrap gap-5 text-xs text-[#888278]">
            <span>距起点 {{ selectedStation.km_from_start }} km</span>
            <span>距目的地还剩 {{ selectedStation.km_to_dest }} km</span>
          </div>

          <p class="pt-1 text-sm leading-7 text-[#161614]">
            {{ selectedStation.exit_hint }}
          </p>
          <p class="text-xs leading-6 text-[#534F49]">
            {{ selectedStation.note }}
          </p>
        </div>

        <div class="space-y-3 md:col-span-5 md:border-l md:border-[#E4DFD4] md:pl-8">
          <div class="text-xs font-semibold tracking-wider text-[#888278] uppercase">
            分段里程与费用
          </div>
          <div class="divide-y divide-[#E4DFD4]">
            <div
              v-for="leg in activeRoute.legs"
              :key="leg.from_name + leg.to_name"
              class="flex items-start justify-between gap-4 py-3 first:pt-1"
            >
              <div>
                <div class="text-sm font-semibold text-[#161614]">
                  {{ leg.from_name }} → {{ leg.to_name }}
                </div>
                <div class="mt-0.5 text-xs text-[#534F49]">{{ legModeLabel(leg.mode) }}</div>
              </div>
              <div class="font-mono-num shrink-0 text-right text-xs">
                <div class="font-semibold text-[#161614]">
                  {{ leg.distance_km }} km · {{ leg.duration_min }} 分
                </div>
                <div class="mt-0.5 text-[#888278]">
                  {{ leg.fare_cny > 0 ? `约 ¥${leg.fare_cny}` : "免费 / 视方式" }}
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- ===== 高德实景地图 + 范围半径圈 ===== -->
    <div v-show="viewMode === 'map'" class="space-y-3">
      <div class="flex flex-wrap items-center gap-2 text-xs">
        <span class="text-[#888278]">点选站点聚焦：</span>
        <button
          v-for="st in activeRoute.stations"
          :key="'jump-' + st.id"
          type="button"
          class="rounded-full border px-3 py-1 transition cursor-pointer"
          :class="
            selectedStation.id === st.id
              ? 'border-[#194A3E] bg-[#194A3E] text-white'
              : 'border-[#DFD9CC] bg-white text-[#534F49] hover:border-[#194A3E]'
          "
          @click="selectStation(st)"
        >
          {{ st.name }} · {{ st.km_from_start }}km
        </button>
      </div>

      <div
        ref="mapEl"
        class="h-[460px] w-full overflow-hidden rounded-[22px] border border-[#E4DFD4]"
      />
    </div>
    </template>
  </section>
</template>
