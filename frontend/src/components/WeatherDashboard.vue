<script setup lang="ts">
import { computed, ref } from "vue";
import { CloudSun, Droplets, Thermometer, Shirt, Clock } from "lucide-vue-next";
import { usePlanStore } from "../stores/usePlanStore";

const store = usePlanStore();
const selectedSlotIdx = ref(0);

type WeatherKind = "sunny" | "cloudy" | "rainy" | "thunder" | "snow";

function classifyWeather(desc: string | null | undefined): WeatherKind {
  const text = desc ?? "";
  if (/(雷|暴|thunder|storm)/i.test(text)) return "thunder";
  if (/(雪|冰雹|snow|sleet)/i.test(text)) return "snow";
  if (/(雨|阵雨|小雨|中雨|大雨|rain|shower)/i.test(text)) return "rainy";
  if (/(云|阴|雾|霾|cloud|overcast|fog)/i.test(text)) return "cloudy";
  return "sunny";
}

function gradientFor(kind: WeatherKind): string {
  switch (kind) {
    case "sunny":
      return "linear-gradient(140deg, #0ea5e9 0%, #2563eb 52%, #1e3a8a 100%)";
    case "cloudy":
      return "linear-gradient(140deg, #334155 0%, #1e293b 55%, #0f172a 100%)";
    case "rainy":
      return "linear-gradient(140deg, #0f766e 0%, #155e75 55%, #0f172a 100%)";
    case "thunder":
      return "linear-gradient(140deg, #4c1d95 0%, #1e1b4b 60%, #090d16 100%)";
    case "snow":
      return "linear-gradient(140deg, #38bdf8 0%, #64748b 60%, #1e293b 100%)";
  }
}

/**
 * 抽取活动当天重点时段（早8/午12/下午15/晚18/晚21）供看板切换
 */
const slots = computed(() => {
  const ws = store.weatherSnapshot;
  if (!ws) return [];
  const list = ws.hourly ?? [];
  if (list.length === 0) {
    return [
      {
        label: "当前实况",
        time: ws.time ?? store.eventDate,
        temp: ws.temperature_2m,
        apparent: ws.apparent_temperature,
        rain: ws.precipitation_probability,
        desc: ws.description ?? "多云",
      },
    ];
  }
  // 优先挑活动日期的 08:00/12:00/15:00/18:00/21:00；找不到则取前 6 个整点
  const targetDate = store.eventDate;
  const sameDay = list.filter((h) => (h.time ?? "").startsWith(targetDate));
  const pool = sameDay.length >= 4 ? sameDay : list.slice(0, 24);
  const picked = pool.filter((_, idx) => idx % Math.max(1, Math.floor(pool.length / 5)) === 0).slice(0, 5);
  return picked.map((h) => ({
    label: (h.time ?? "").slice(11, 16) || "时段",
    time: h.time ?? "",
    temp: h.temperature_2m ?? ws.temperature_2m,
    apparent: h.apparent_temperature ?? ws.apparent_temperature,
    rain: h.precipitation_probability ?? ws.precipitation_probability,
    desc: h.description ?? ws.description ?? "多云",
  }));
});

const activeSlot = computed(() => {
  if (slots.value.length === 0) return null;
  const idx = Math.min(selectedSlotIdx.value, slots.value.length - 1);
  return slots.value[idx];
});

const activeKind = computed<WeatherKind>(() => classifyWeather(activeSlot.value?.desc));

const wearCard = computed(() => {
  return store.cards?.interview_day.wear[0] ?? null;
});
</script>

<template>
  <section
    data-testid="weather-dashboard"
    class="glass-panel rounded-3xl p-5"
  >
    <div class="mb-4 flex items-center justify-between">
      <div class="flex items-center gap-2.5">
        <span class="flex h-8 w-8 items-center justify-center rounded-xl bg-amber-500/20 text-amber-300">
          <CloudSun class="h-4 w-4" />
        </span>
        <div>
          <h3 class="text-sm font-bold text-white">南京软件谷动态气象与穿搭看板</h3>
          <p class="text-xs text-slate-400">
            实时接入 Open-Meteo 南京坐标逐小时预报（含体感温度与降水概率）
          </p>
        </div>
      </div>

      <span class="rounded-full border border-white/15 bg-white/5 px-3 py-1 text-xs text-slate-300">
        数据源：{{ store.weatherSnapshot?.source === "open_meteo" ? "Open-Meteo 实时" : store.weatherSnapshot?.source ?? "待获取" }}
      </span>
    </div>

    <div
      v-if="!activeSlot"
      class="rounded-2xl border border-dashed border-white/15 p-10 text-center text-sm text-slate-400"
    >
      发送行程意图后，这里将实时展示南京软件谷逐小时气象动画看板。
    </div>

    <div v-else class="grid gap-5 lg:grid-cols-12">
      <!-- 左侧：TripStar 标志性动态渐变气候主卡 -->
      <div
        class="relative flex min-h-[290px] flex-col justify-between overflow-hidden rounded-3xl p-6 text-white shadow-xl lg:col-span-5"
        :style="{ background: gradientFor(activeKind) }"
      >
        <div class="flex items-start justify-between">
          <div>
            <div class="text-xs font-semibold uppercase tracking-widest text-white/75">
              NANJING · YUNMICHENG
            </div>
            <div class="mt-1 text-2xl font-bold">{{ store.eventDate }}</div>
            <div class="text-xs text-white/80">时段 {{ activeSlot.label }}</div>
          </div>

          <!-- 纯 CSS 动画天气图形 -->
          <div class="weather-glyph" :class="`kind-${activeKind}`" aria-hidden="true">
            <div v-if="activeKind === 'sunny'" class="css-sun" />
            <div v-else-if="activeKind === 'cloudy'" class="css-cloud" />
            <div v-else class="css-cloud css-rain-cloud">
              <span class="rain-drop d1" />
              <span class="rain-drop d2" />
              <span class="rain-drop d3" />
            </div>
          </div>
        </div>

        <div class="mt-6">
          <div class="text-6xl font-extrabold tracking-tight tabular-nums">
            {{ activeSlot.temp !== null && activeSlot.temp !== undefined ? `${Math.round(activeSlot.temp)}°C` : "--" }}
          </div>
          <div class="mt-1 text-lg font-semibold text-white/95">
            {{ activeSlot.desc }}
          </div>
        </div>
      </div>

      <!-- 右侧：分时切换卡 + 五维穿衣指标 -->
      <div class="flex flex-col justify-between gap-4 lg:col-span-7">
        <!-- 分时切换条 -->
        <div class="grid grid-cols-5 gap-2">
          <button
            v-for="(slot, idx) in slots"
            :key="slot.time + idx"
            type="button"
            class="rounded-2xl border p-3 text-center transition cursor-pointer"
            :class="
              selectedSlotIdx === idx
                ? 'border-sky-400 bg-sky-500/20 text-white shadow-md'
                : 'border-white/10 bg-white/5 text-slate-300 hover:bg-white/10'
            "
            @click="selectedSlotIdx = idx"
            @mouseenter="selectedSlotIdx = idx"
          >
            <div class="text-[11px] font-medium opacity-80 tabular-nums">{{ slot.label }}</div>
            <div class="mt-1.5 text-base font-bold tabular-nums">
              {{ slot.temp !== null && slot.temp !== undefined ? `${Math.round(slot.temp)}°` : "--" }}
            </div>
            <div class="mt-0.5 truncate text-[10px] opacity-75">{{ slot.desc }}</div>
          </button>
        </div>

        <!-- 指标网格 -->
        <div class="grid gap-3 sm:grid-cols-3">
          <div class="rounded-2xl border border-white/10 bg-white/5 p-3.5">
            <div class="flex items-center gap-1.5 text-xs text-slate-400">
              <Thermometer class="h-3.5 w-3.5 text-sky-400" />
              体感温度
            </div>
            <div class="mt-1.5 text-xl font-bold text-white tabular-nums">
              {{ activeSlot.apparent !== null && activeSlot.apparent !== undefined ? `${activeSlot.apparent}°C` : "未提供" }}
            </div>
          </div>

          <div class="rounded-2xl border border-white/10 bg-white/5 p-3.5">
            <div class="flex items-center gap-1.5 text-xs text-slate-400">
              <Droplets class="h-3.5 w-3.5 text-teal-400" />
              降水概率
            </div>
            <div class="mt-1.5 text-xl font-bold text-white tabular-nums">
              {{ activeSlot.rain !== null && activeSlot.rain !== undefined ? `${activeSlot.rain}%` : "未提供" }}
            </div>
          </div>

          <div class="rounded-2xl border border-white/10 bg-white/5 p-3.5">
            <div class="flex items-center gap-1.5 text-xs text-slate-400">
              <Clock class="h-3.5 w-3.5 text-amber-400" />
              活动锚点
            </div>
            <div class="mt-1.5 text-xl font-bold text-white tabular-nums">
              {{ store.eventTime }}
            </div>
          </div>
        </div>

        <!-- 联动穿搭建议 -->
        <div class="rounded-2xl border border-emerald-400/25 bg-emerald-500/10 p-4">
          <div class="flex items-center gap-1.5 text-xs font-bold text-emerald-300">
            <Shirt class="h-4 w-4" />
            联动穿搭与随身物资建议（非固定 26℃ 公式）
          </div>
          <p class="mt-1.5 text-sm leading-6 text-slate-100">
            {{ wearCard?.detail ?? "建议根据体感温度准备轻便分层外套，并提前确认邀请函与证件。" }}
          </p>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.weather-glyph {
  position: relative;
  width: 64px;
  height: 64px;
}

.css-sun {
  width: 44px;
  height: 44px;
  border-radius: 9999px;
  background: radial-gradient(circle, #fef08a 20%, #f59e0b 100%);
  box-shadow: 0 0 28px rgba(250, 204, 21, 0.75);
  animation: pulse-sun 4s ease-in-out infinite;
}

.css-cloud {
  position: relative;
  top: 16px;
  width: 56px;
  height: 22px;
  border-radius: 9999px;
  background: rgba(255, 255, 255, 0.92);
  box-shadow: 0 8px 20px rgba(0, 0, 0, 0.22);
  animation: float-cloud 4.5s ease-in-out infinite;
}

.css-cloud::before {
  content: "";
  position: absolute;
  top: -12px;
  left: 10px;
  width: 24px;
  height: 24px;
  border-radius: 9999px;
  background: rgba(255, 255, 255, 0.95);
}

.css-cloud::after {
  content: "";
  position: absolute;
  top: -8px;
  right: 10px;
  width: 18px;
  height: 18px;
  border-radius: 9999px;
  background: rgba(255, 255, 255, 0.92);
}

.rain-drop {
  position: absolute;
  bottom: -16px;
  width: 3px;
  height: 10px;
  border-radius: 9999px;
  background: #7dd3fc;
  animation: fall-rain 1.2s linear infinite;
}
.rain-drop.d1 { left: 12px; animation-delay: 0s; }
.rain-drop.d2 { left: 26px; animation-delay: 0.4s; }
.rain-drop.d3 { left: 40px; animation-delay: 0.8s; }

@keyframes pulse-sun {
  0%, 100% { transform: scale(1); }
  50% { transform: scale(1.08); }
}
@keyframes float-cloud {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-5px); }
}
@keyframes fall-rain {
  0% { transform: translateY(0); opacity: 1; }
  100% { transform: translateY(14px); opacity: 0; }
}
</style>
