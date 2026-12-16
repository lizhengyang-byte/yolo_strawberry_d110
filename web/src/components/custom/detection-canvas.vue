<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { getTargetColor, getTargetLabel } from '@/constants/strawberry';

defineOptions({
  name: 'DetectionCanvas'
});

interface Props {
  /** image source (data url or http url) */
  src: string;
  /** targets to draw */
  targets: Api.Strawberry.Target[];
  /** natural width of the image */
  imageWidth?: number | null;
  /** natural height of the image */
  imageHeight?: number | null;
  /** the highlighted target, drawn with a thicker stroke */
  activeIndex?: number | null;
}

const props = withDefaults(defineProps<Props>(), {
  imageWidth: null,
  imageHeight: null,
  activeIndex: null
});

const loaded = ref(false);
const naturalWidth = ref(props.imageWidth || 0);
const naturalHeight = ref(props.imageHeight || 0);
const failed = ref(false);

/** the boxes are positioned in percentages, so they follow the image size */
const boxes = computed(() => {
  const width = naturalWidth.value || props.imageWidth || 0;
  const height = naturalHeight.value || props.imageHeight || 0;

  if (!width || !height) return [];

  return props.targets.map((target, index) => ({
    key: `${target.targetCode}-${index}`,
    index,
    code: target.targetCode,
    label: `${getTargetLabel(target.targetCode)} ${(target.confidence * 100).toFixed(1)}%`,
    color: getTargetColor(target.targetCode),
    left: `${(target.bbox.x / width) * 100}%`,
    top: `${(target.bbox.y / height) * 100}%`,
    width: `${(target.bbox.width / width) * 100}%`,
    height: `${(target.bbox.height / height) * 100}%`
  }));
});

function handleLoad(event: Event) {
  const img = event.target as HTMLImageElement;

  naturalWidth.value = img.naturalWidth;
  naturalHeight.value = img.naturalHeight;
  loaded.value = true;
  failed.value = false;
}

function handleError() {
  failed.value = true;
  loaded.value = false;
}

watch(
  () => props.src,
  () => {
    loaded.value = false;
    failed.value = false;
  }
);
</script>

<template>
  <div class="relative w-full flex-center overflow-hidden rd-8px bg-[var(--layout-bg-color)]">
    <NEmpty v-if="failed" description="图片无法预览（算法服务需能读取该路径）" class="py-48px" />
    <div v-else class="relative max-w-full">
      <img
        :src="src"
        alt="检测结果"
        class="block max-h-560px w-auto max-w-full select-none object-contain"
        @load="handleLoad"
        @error="handleError"
      />
      <template v-if="loaded">
        <div
          v-for="box in boxes"
          :key="box.key"
          class="absolute box-border border-2 transition-all duration-150"
          :class="activeIndex === box.index ? 'z-10' : 'z-1 opacity-90'"
          :style="{
            left: box.left,
            top: box.top,
            width: box.width,
            height: box.height,
            borderColor: box.color,
            borderWidth: activeIndex === box.index ? '3px' : '2px',
            boxShadow: activeIndex === box.index ? `0 0 0 2px ${box.color}40` : 'none'
          }"
        >
          <span
            class="absolute left-[-2px] top-[-20px] whitespace-nowrap rd-t-4px px-4px py-1px text-11px font-medium text-white"
            :style="{ backgroundColor: box.color }"
          >
            {{ box.label }}
          </span>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped></style>
