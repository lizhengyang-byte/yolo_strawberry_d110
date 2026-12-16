<script setup lang="ts">
import { computed } from 'vue';
import { getTargetColor, getTargetIcon, getTargetLabel } from '@/constants/strawberry';

defineOptions({
  name: 'TargetLegend'
});

interface Props {
  /** target code */
  code: string;
  /** count to display */
  count?: number | null;
  /** whether to show the label text */
  showLabel?: boolean;
  /** size of the color dot in px */
  size?: number;
}

const props = withDefaults(defineProps<Props>(), {
  count: undefined,
  showLabel: true,
  size: 10
});

const color = computed(() => getTargetColor(props.code));
const label = computed(() => getTargetLabel(props.code));
const icon = computed(() => getTargetIcon(props.code));
const shownCount = computed(() => (props.count === undefined || props.count === null ? 0 : props.count));
</script>

<template>
  <div class="flex-y-center gap-6px">
    <SvgIcon :icon="icon" class="text-16px" :style="{ color }" />
    <span v-if="showLabel" class="text-13px text-[var(--base-text-color)] opacity-80">{{ label }}</span>
    <span v-if="count !== undefined" class="text-14px font-semibold tabular-nums" :style="{ color }">{{ shownCount }}</span>
  </div>
</template>

<style scoped></style>
