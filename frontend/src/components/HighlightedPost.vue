<script setup lang="ts">
import { computed } from "vue";
import type { ExtractedClaim, Light, VerificationVerdict } from "../types/api";
import { LIGHT_PRIORITY } from "../utils/labels";

interface ClaimPair {
  claimId: string;
  claim: ExtractedClaim;
  verdict?: VerificationVerdict;
}

interface TextSegment {
  key: string;
  text: string;
  claimIds: string[];
  light: Light | null;
  sharedCount: number;
}

const props = defineProps<{
  rawText: string;
  pairs: ClaimPair[];
  selectedClaimId: string | null;
}>();

const emit = defineEmits<{
  (e: "select", claimId: string): void;
}>();

const segments = computed<TextSegment[]>(() => {
  const chars = Array.from(props.rawText);
  const totalLen = chars.length;
  if (totalLen === 0) return [];

  const spanMap = new Map<
    string,
    { start: number; end: number; claimIds: string[]; light: Light }
  >();

  for (const item of props.pairs) {
    const { start, end } = item.claim;
    if (start < 0 || end <= start || end > totalLen) continue;
    const spanKey = `${start}:${end}`;
    const light: Light = item.verdict?.light ?? "yellow";
    const existing = spanMap.get(spanKey);
    if (existing) {
      existing.claimIds.push(item.claimId);
      if (LIGHT_PRIORITY[light] > LIGHT_PRIORITY[existing.light]) {
        existing.light = light;
      }
    } else {
      spanMap.set(spanKey, {
        start,
        end,
        claimIds: [item.claimId],
        light,
      });
    }
  }

  const sorted = Array.from(spanMap.values()).sort(
    (a, b) => a.start - b.start || b.end - a.end
  );

  const out: TextSegment[] = [];
  let cursor = 0;

  for (const span of sorted) {
    if (span.start < cursor) continue;
    if (span.start > cursor) {
      out.push({
        key: `plain-${cursor}-${span.start}`,
        text: chars.slice(cursor, span.start).join(""),
        claimIds: [],
        light: null,
        sharedCount: 0,
      });
    }
    out.push({
      key: `span-${span.start}-${span.end}`,
      text: chars.slice(span.start, span.end).join(""),
      claimIds: span.claimIds,
      light: span.light,
      sharedCount: span.claimIds.length,
    });
    cursor = span.end;
  }

  if (cursor < totalLen) {
    out.push({
      key: `plain-${cursor}-${totalLen}`,
      text: chars.slice(cursor).join(""),
      claimIds: [],
      light: null,
      sharedCount: 0,
    });
  }

  return out;
});
</script>

<template>
  <div data-testid="highlighted-post" class="leading-8 text-[#35332F]">
    <div class="mb-3 flex items-center justify-between border-b border-[#E4DFD4] pb-2">
      <h3 class="text-xs font-semibold text-[#534F49]">社区原帖逐句标色</h3>
      <span class="text-[11px] text-[#888278]">点彩色句段看依据</span>
    </div>

    <p class="whitespace-pre-wrap break-words text-[14.5px] leading-[1.95]">
      <template v-for="seg in segments" :key="seg.key">
        <button
          v-if="seg.light"
          type="button"
          :data-testid="`highlight-${seg.claimIds[0]}`"
          class="relative mx-0.5 inline rounded px-1 py-0.5 text-left transition cursor-pointer border-b-2"
          :class="[
            seg.light === 'green' && 'bg-[#E9F1EE] border-[#1D6A4A] text-[#14432F] hover:bg-[#dcebe5]',
            seg.light === 'yellow' && 'bg-[#FDF4E7] border-[#B36B19] text-[#6F410D] hover:bg-[#fae8ce]',
            seg.light === 'red' && 'bg-[#FAF0EF] border-[#B63A35] text-[#7A231F] hover:bg-[#f5dfdd]',
            seg.claimIds.includes(selectedClaimId ?? '') && 'ring-2 ring-[#194A3E] ring-offset-1 ring-offset-[#F6F4EF]',
          ]"
          @click="emit('select', seg.claimIds[0])"
        >
          <span>{{ seg.text }}</span>
          <sup
            v-if="seg.sharedCount > 1"
            :data-testid="`shared-badge-${seg.claimIds[0]}`"
            class="font-mono-num ml-1 inline-flex items-center rounded bg-[#194A3E] px-1 py-0.2 text-[10px] font-semibold leading-none text-white"
            title="该原文包含多条独立核验断言"
          >
            ×{{ seg.sharedCount }}
          </sup>
        </button>
        <span v-else>{{ seg.text }}</span>
      </template>
    </p>
  </div>
</template>
