<script setup lang="ts">
import { computed } from 'vue';
import { TARGET_COLORS } from '@/constants/strawberry';

defineOptions({
  name: 'RipenessBar'
});

interface Props {
  ripe?: number | null;
  unripe?: number | null;
  stem?: number | null;
  /** height of the bar in px */
  height?: number;
}

const props = withDefaults(defineProps<Props>(), {
  ripe: 0,
  unripe: 0,
  stem: 0,
  height: 10
});

const total = computed(() => (props.ripe || 0) + (props.unripe || 0) + (props.stem || 0));

const segments = computed(() => {
  const totalCount = total.value;

  if (!totalCount) return [];

  return [
    { key: 'RP', value: props.ripe || 0, color: TARGET_COLORS.RP },
    { key: 'UR', value: props.unripe || 0, color: TARGET_COLORS.UR },
    { key: 'PD', value: props.stem || 0, color: TARGET_COLORS.PD }
  ].filter(item => item.value > 0);
});

function percent(value: number) {
  return `${((value / total.value) * 100).toFixed(1)}%`;
}
</script>

<template>
  <div class="w-full">
    <div
      v-if="total"
      class="w-full flex overflow-hidden rounded-full bg-[var(--layout-bg-color)]"
      :style="{ height: `${height}px` }"
    >
      <div
        v-for="item in segments"
        :key="item.key"
        class="h-full transition-all duration-500"
        :style="{ width: percent(item.value), backgroundColor: item.color }"
        :title="`${item.key}: ${item.value}`"
      ></div>
    </div>
    <div v-else class="w-full rounded-full bg-[var(--layout-bg-color)]" :style="{ height: `${height}px` }"></div>
  </div>
</template>

<style scoped></style>
