<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useEcharts } from '@/hooks/common/echarts';
import { createMockForecast, createMockHeatmap, createMockReviewQueue } from '@/utils/mock';
import { getTargetColor } from '@/constants/strawberry';

defineOptions({
  name: 'ForecastPage'
});

const horizon = ref<7 | 14>(14);
const reviewFilter = ref<'all' | 'pending' | 'confirmed' | 'rejected'>('all');

const forecast = computed(() => createMockForecast(20, horizon.value));
const heatmap = computed(() => createMockHeatmap(31));
const reviewQueue = ref(createMockReviewQueue(7, 12));

const totals = computed(() => {
  const rows = forecast.value;
  const harvestKg = rows.reduce((sum, row) => sum + row.harvestKg, 0);

  return {
    harvestKg: Number(harvestKg.toFixed(1)),
    peak: rows.reduce((max, row) => (row.harvestKg > max.harvestKg ? row : max), rows[0]),
    ripe: rows.reduce((sum, row) => sum + row.ripeCount, 0),
    avg: Number((harvestKg / rows.length).toFixed(1))
  };
});

const heatRange = computed(() => {
  const values = heatmap.value.cells.map(cell => cell.value);

  return { min: Math.min(...values), max: Math.max(...values) };
});

function heatColor(value: number) {
  const { min, max } = heatRange.value;
  const ratio = max === min ? 0.5 : (value - min) / (max - min);

  // leaf green (low) -> strawberry red (high)
  const from = [91, 185, 116];
  const to = [229, 56, 79];
  const channel = (index: number) => Math.round(from[index] + (to[index] - from[index]) * ratio);

  return `rgb(${channel(0)}, ${channel(1)}, ${channel(2)})`;
}

const { domRef, updateOptions } = useEcharts(() => ({
  tooltip: {
    trigger: 'axis',
    axisPointer: { type: 'cross' },
    valueFormatter: (value: unknown) => `${value} kg`
  },
  legend: { data: ['预计可采收量'], top: 0, icon: 'roundRect', itemWidth: 12, itemHeight: 8 },
  grid: { left: 8, right: 12, bottom: 8, top: 36, containLabel: true },
  xAxis: {
    type: 'category',
    boundaryGap: false,
    data: [] as string[],
    axisLine: { lineStyle: { opacity: 0.2 } },
    axisLabel: { opacity: 0.7 }
  },
  yAxis: {
    type: 'value',
    name: 'kg',
    splitLine: { lineStyle: { opacity: 0.12 } }
  },
  series: [
    {
      name: '预计可采收量',
      type: 'line',
      smooth: true,
      symbolSize: 6,
      color: getTargetColor('RP'),
      lineStyle: { width: 3 },
      areaStyle: {
        color: {
          type: 'linear',
          x: 0,
          y: 0,
          x2: 0,
          y2: 1,
          colorStops: [
            { offset: 0, color: `${getTargetColor('RP')}55` },
            { offset: 1, color: `${getTargetColor('RP')}05` }
          ]
        }
      },
      data: [] as number[]
    }
  ]
}));

function updateChart() {
  updateOptions(opts => {
    opts.xAxis.data = forecast.value.map(row => row.label);
    opts.series[0].data = forecast.value.map(row => row.harvestKg);

    return opts;
  });
}

// keep the chart in sync with the horizon switch
watch(forecast, updateChart, { immediate: true, deep: true });

const filteredReview = computed(() => {
  if (reviewFilter.value === 'all') return reviewQueue.value;

  return reviewQueue.value.filter(item => item.status === reviewFilter.value);
});

const reviewStats = computed(() => ({
  total: reviewQueue.value.length,
  pending: reviewQueue.value.filter(item => item.status === 'pending').length,
  confirmed: reviewQueue.value.filter(item => item.status === 'confirmed').length,
  rejected: reviewQueue.value.filter(item => item.status === 'rejected').length
}));

const KIND_META = {
  missed: { label: '疑似漏检', type: 'error' as const, icon: 'mdi:eye-off-outline' },
  'false-positive': { label: '疑似误检', type: 'warning' as const, icon: 'mdi:alert-decagram-outline' },
  'low-confidence': { label: '低置信度', type: 'info' as const, icon: 'mdi:help-circle-outline' }
};

function setReviewStatus(id: string, status: 'confirmed' | 'rejected') {
  const item = reviewQueue.value.find(row => row.id === id);

  if (item) item.status = status;
}

function formatTime(iso: string) {
  return new Date(iso).toLocaleString('zh-CN', { hour12: false });
}
</script>

<template>
  <NSpace vertical :size="16">
    <NAlert type="info" :bordered="false" class="rd-8px">
      产量预测与复核标注的后端接口尚未实现，本页使用<strong>模拟数据</strong>演示交互与版式。
      预测口径：按成熟果像素面积 × 标定系数估算单果重，叠加成熟速率得到未来 7–14 天上市量。
    </NAlert>

    <NGrid :cols="4" :x-gap="12" :y-gap="12" responsive="screen" item-responsive>
      <NGi span="2 s:1">
        <div class="rd-8px bg-[var(--container-bg-color)] p-16px shadow-sm">
          <div class="flex-y-center gap-6px text-13px opacity-70">
            <SvgIcon icon="mdi:scale-balance" class="text-16px" />
            <span>未来 {{ horizon }} 天可采收</span>
          </div>
          <div class="mt-8px text-28px font-bold tabular-nums">{{ totals.harvestKg }} <span class="text-14px font-normal opacity-60">kg</span></div>
        </div>
      </NGi>
      <NGi span="2 s:1">
        <div class="rd-8px bg-[var(--container-bg-color)] p-16px shadow-sm">
          <div class="flex-y-center gap-6px text-13px opacity-70">
            <SvgIcon icon="mdi:chart-bell-curve-cumulative" class="text-16px" />
            <span>日均上市量</span>
          </div>
          <div class="mt-8px text-28px font-bold tabular-nums">{{ totals.avg }} <span class="text-14px font-normal opacity-60">kg/天</span></div>
        </div>
      </NGi>
      <NGi span="2 s:1">
        <div class="rd-8px bg-[var(--container-bg-color)] p-16px shadow-sm">
          <div class="flex-y-center gap-6px text-13px opacity-70">
            <SvgIcon icon="mdi:arrow-up-bold-circle-outline" class="text-16px" />
            <span>峰值日</span>
          </div>
          <div class="mt-8px text-28px font-bold tabular-nums">{{ totals.peak.harvestKg }} <span class="text-14px font-normal opacity-60">kg · {{ totals.peak.label }}</span></div>
        </div>
      </NGi>
      <NGi span="2 s:1">
        <div class="rd-8px bg-[var(--container-bg-color)] p-16px shadow-sm">
          <div class="flex-y-center gap-6px text-13px opacity-70">
            <SvgIcon icon="mdi:fruit-cherries" class="text-16px" />
            <span>预计成熟果数</span>
          </div>
          <div class="mt-8px text-28px font-bold tabular-nums">{{ totals.ripe }}</div>
        </div>
      </NGi>
    </NGrid>

    <NCard :bordered="false" class="card-wrapper">
      <template #header>按日期的产量预测曲线</template>
      <template #header-extra>
        <NRadioGroup v-model:value="horizon" size="small">
          <NRadioButton :value="7">未来 7 天</NRadioButton>
          <NRadioButton :value="14">未来 14 天</NRadioButton>
        </NRadioGroup>
      </template>
      <div ref="domRef" class="h-320px w-full"></div>
    </NCard>

    <NGrid :x-gap="16" :y-gap="16" responsive="screen" item-responsive>
      <NGi span="24 l:12">
        <NCard title="热力分布（每层预计可采收量 kg）" :bordered="false" class="card-wrapper">
          <div class="overflow-auto">
            <div class="min-w-420px">
              <div class="mb-6px grid grid-cols-[64px_repeat(8,minmax(0,1fr))] gap-6px text-12px opacity-60">
                <span></span>
                <span v-for="bay in heatmap.bays" :key="bay" class="text-center">{{ bay }}</span>
              </div>
              <div
                v-for="layer in heatmap.layers"
                :key="layer"
                class="mb-6px grid grid-cols-[64px_repeat(8,minmax(0,1fr))] items-center gap-6px"
              >
                <span class="text-13px opacity-70">{{ layer }}</span>
                <div
                  v-for="cell in heatmap.cells.filter(item => item.layer === layer)"
                  :key="`${cell.bay}-${cell.layer}`"
                  class="h-46px flex-center rd-6px text-12px font-medium text-white transition-transform hover:scale-105"
                  :style="{ backgroundColor: heatColor(cell.value) }"
                  :title="`${cell.bay} ${cell.layer}：${cell.value} kg（成熟 ${cell.ripe} · 未熟 ${cell.unripe}）`"
                >
                  {{ cell.value }}
                </div>
              </div>
            </div>
          </div>
          <div class="mt-12px flex-y-center gap-10px text-12px opacity-70">
            <span>低</span>
            <div
              class="h-8px flex-1 rd-full"
              style="background: linear-gradient(to right, rgb(91, 185, 116), rgb(229, 56, 79))"
            ></div>
            <span>高（{{ heatRange.min }} – {{ heatRange.max }} kg）</span>
          </div>
        </NCard>
      </NGi>

      <NGi span="24 l:12">
        <NCard :bordered="false" class="card-wrapper">
          <template #header>复核标注队列</template>
          <template #header-extra>
            <NRadioGroup v-model:value="reviewFilter" size="small">
              <NRadioButton value="all">全部 {{ reviewStats.total }}</NRadioButton>
              <NRadioButton value="pending">待复核 {{ reviewStats.pending }}</NRadioButton>
              <NRadioButton value="confirmed">已确认 {{ reviewStats.confirmed }}</NRadioButton>
            </NRadioGroup>
          </template>

          <div class="max-h-360px overflow-auto">
            <div
              v-for="item in filteredReview"
              :key="item.id"
              class="flex items-start justify-between gap-12px border-b border-b-[var(--layout-bg-color)] py-12px"
            >
              <div class="min-w-0 flex-1">
                <div class="flex-y-center gap-8px">
                  <NTag size="small" :type="KIND_META[item.kind].type" :bordered="false">
                    <template #icon>
                      <SvgIcon :icon="KIND_META[item.kind].icon" />
                    </template>
                    {{ KIND_META[item.kind].label }}
                  </NTag>
                  <span class="text-13px font-medium">{{ item.bay }} 棚</span>
                  <span class="text-12px opacity-50">{{ formatTime(item.capturedAt) }}</span>
                </div>
                <div class="mt-4px text-13px opacity-70">{{ item.note }}</div>
                <div class="mt-2px text-12px opacity-50">
                  置信度 {{ (item.confidence * 100).toFixed(1) }}% · 检测目标 {{ item.result.targetCount }} 个
                </div>
              </div>

              <NSpace :size="4" align="center">
                <NTag v-if="item.status === 'confirmed'" size="small" type="success" :bordered="false">已确认</NTag>
                <NTag v-else-if="item.status === 'rejected'" size="small" type="default" :bordered="false">已忽略</NTag>
                <template v-else>
                  <NButton size="tiny" type="primary" secondary @click="setReviewStatus(item.id, 'confirmed')">
                    确认
                  </NButton>
                  <NButton size="tiny" quaternary @click="setReviewStatus(item.id, 'rejected')">忽略</NButton>
                </template>
              </NSpace>
            </div>
          </div>
        </NCard>
      </NGi>
    </NGrid>
  </NSpace>
</template>

<style scoped></style>
