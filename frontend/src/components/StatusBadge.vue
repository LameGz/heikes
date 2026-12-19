<script setup lang="ts">
import type { Light } from "../types/api";
import { LIGHT_LABEL } from "../utils/labels";

defineProps<{
  light: Light;
  label?: string;
}>();
</script>

<template>
  <span
    class="inline-flex shrink-0 items-center gap-1.5 text-xs font-medium"
    :class="{
      'text-[#1D6A4A]': light === 'green',
      'text-[#B36B19]': light === 'yellow',
      'text-[#B63A35]': light === 'red',
    }"
  >
    <span
      class="h-1.5 w-1.5 rounded-full"
      :class="{
        'bg-[#1D6A4A]': light === 'green',
        'bg-[#B36B19]': light === 'yellow',
        'bg-[#B63A35]': light === 'red',
      }"
    />
    {{ label ?? LIGHT_LABEL[light] }}
  </span>
</template>
