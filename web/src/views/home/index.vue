<script setup lang="ts">
import { computed, onMounted } from 'vue';
import { useRouterPush } from '@/hooks/common/router';
import { useServiceStore } from '@/store/modules/service';
import { useEcharts } from '@/hooks/common/echarts';
import { getTargetColor } from '@/constants/strawberry';
import { createMockForecast, createMockHeatmap, createMockReviewQueue } from '@/utils/mock';

defineOptions({
  name: 'HomePage'
});

const serviceStore = useServiceStore();
const { routerPushByKey } = useRouterPush();

const forecast = computed(() => createMockForecast(20, 14));
const heatmap = computed(() => createMockHeatmap(31));
const reviewQueue = computed(() => createMockReviewQueue(7, 12));

const pendingReview = computed(() => reviewQueue.value.filter(item => item.status === 'pending').length);

const totalHarvest = computed(() => Number(forecast.value.reduce((sum, row) => sum + row.harvestKg, 0).toFixed(1)));

const todayHarvest = computed(() => forecast.value[0]?.harvestKg || 0);

const tiles = computed(() => [
  {
    key: 'harvest',
    title: '今日可采收',
    value: `${todayHarvest.value}`,
    unit: 'kg',
    icon: 'mdi:basket-fill',
    color: getTargetColor('RP')
  },
  {
    key: 'forecast',
    title: '14 天预计上市',
    value: `${totalHarvest.value}`,
    unit: 'kg',
    icon: 'mdi:chart-timeline-variant',
    color: '#e6a23c'
  },
  {
    key: 'bays',
    title: '在巡棚数',
    value: `${heatmap.value.bays.length}`,
    unit: '个',
    icon: 'mdi:greenhouse',
    color: '#4d9b5e'
  },
  {
    key: 'review',
    title: '待复核样本',
    value: `${pendingReview.value}`,
    unit: '条',
    icon: 'mdi:clipboard-alert-outline',
    color: '#2080f0'
  }
]);

const { domRef: lineRef, updateOptions: updateLine } = useEcharts(() => ({
  tooltip: { trigger: 'axis', axisPointer: { type: 'cross' } },
  legend: { data: ['预计可采收量'], top: 0, icon: 'roundRect', itemWidth: 12, itemHeight: 8 },
  grid: { left: 8, right: 12, bottom: 8, top: 36, containLabel: true },
  xAxis: {
    type: 'category',
    boundaryGap: false,
    data: [] as string[],
    axisLine: { lineStyle: { opacity: 0.2 } },
    axisLabel: { opacity: 0.7 }
  },
  yAxis: { type: 'value', name: 'kg', splitLine: { lineStyle: { opacity: 0.12 } } },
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

const { domRef: pieRef, updateOptions: updatePie } = useEcharts(() => ({
  tooltip: { trigger: 'item', formatter: '{b}: {c} kg ({d}%)' },
  legend: { bottom: 0, icon: 'circle', itemWidth: 10, itemHeight: 10 },
  series: [
    {
      name: '成熟度构成',
      type: 'pie',
      radius: ['48%', '72%'],
      center: ['50%', '45%'],
      itemStyle: { borderRadius: 6, borderColor: 'transparent', borderWidth: 2 },
      label: { show: false },
      data: [] as { name: string; value: number; itemStyle: { color: string } }[]
    }
  ]
}));

function updateCharts() {
  updateLine(opts => {
    opts.xAxis.data = forecast.value.map(row => row.label);
    opts.series[0].data = forecast.value.map(row => row.harvestKg);

    return opts;
  });

  const ripeKg = heatmap.value.cells.reduce((sum, cell) => sum + cell.ripe * 0.022, 0);
  const unripeKg = heatmap.value.cells.reduce((sum, cell) => sum + cell.unripe * 0.012, 0);

  updatePie(opts => {
    opts.series[0].data = [
      { name: '成熟果', value: Number(ripeKg.toFixed(1)), itemStyle: { color: getTargetColor('RP') } },
      { name: '未成熟果', value: Number(unripeKg.toFixed(1)), itemStyle: { color: getTargetColor('UR') } }
    ];

    return opts;
  });
}

onMounted(() => {
  serviceStore.check();
  updateCharts();
});
</script>

<template>
  <NSpace vertical :size="16">
    <div class="relative overflow-hidden rd-12px p-24px text-white" style="background: linear-gradient(120deg, #c2253d 0%, #e5384f 55%, #f0785a 100%)">
      <div class="relative z-1">
        <div class="text-22px font-bold">草莓果实识别与产量预测</div>
        <div class="mt-6px max-w-560px text-14px opacity-90">
          看得准 · 数得清 · 报得出 —— 识别青果 / 转色果 / 成熟果，结合像素面积与标定参数估算单果重与未来 7–14 天上市量。
        </div>
        <NSpace class="mt-16px" :size="10">
          <NButton size="small" secondary @click="routerPushByKey('detect')">
            <template #icon>
              <SvgIcon icon="mdi:magnify-scan" />
            </template>
            单片识别
          </NButton>
          <NButton size="small" secondary @click="routerPushByKey('video')">
            <template #icon>
              <SvgIcon icon="mdi:video-outline" />
            </template>
            视频识别
          </NButton>
          <NButton size="small" secondary @click="routerPushByKey('batch')">
            <template #icon>
              <SvgIcon icon="mdi:layers-triple-outline" />
            </template>
            批量任务
          </NButton>
        </NSpace>
      </div>
      <SvgIcon icon="mdi:fruit-cherries" class="absolute -bottom-24px -right-10px text-220px opacity-15" />
    </div>

    <NAlert v-if="serviceStore.isDemo" type="warning" :bordered="false" class="rd-8px">
      算法服务未启动（{{ serviceStore.lastError }}），看板数据为演示数据。启动命令：
      <code>python -m uvicorn webtask.app.main:app --host 0.0.0.0 --port 8000</code>
    </NAlert>

    <NGrid :cols="4" :x-gap="12" :y-gap="12" responsive="screen" item-responsive>
      <NGi v-for="tile in tiles" :key="tile.key" span="2 s:1">
        <div class="rd-8px bg-[var(--container-bg-color)] p-16px shadow-sm">
          <div class="flex-y-center justify-between">
            <span class="text-13px opacity-70">{{ tile.title }}</span>
            <div
              class="h-34px w-34px flex-center rd-8px"
              :style="{ backgroundColor: `${tile.color}1f`, color: tile.color }"
            >
              <SvgIcon :icon="tile.icon" class="text-20px" />
            </div>
          </div>
          <div class="mt-8px flex items-baseline gap-4px">
            <span class="text-28px font-bold tabular-nums">{{ tile.value }}</span>
            <span class="text-13px opacity-60">{{ tile.unit }}</span>
          </div>
        </div>
      </NGi>
    </NGrid>

    <NGrid :x-gap="16" :y-gap="16" responsive="screen" item-responsive>
      <NGi span="24 l:16">
        <NCard title="未来 14 天预计上市量" :bordered="false" class="card-wrapper">
          <div ref="lineRef" class="h-300px w-full"></div>
        </NCard>
      </NGi>
      <NGi span="24 l:8">
        <NCard title="果实成熟度构成" :bordered="false" class="card-wrapper">
          <div ref="pieRef" class="h-300px w-full"></div>
        </NCard>
      </NGi>
    </NGrid>
  </NSpace>
</template>

<style scoped></style>
