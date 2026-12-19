<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue';
import { EMPIRICAL_LABEL, getTargetColor, GRADE_COLORS, GRADE_LABELS, GRADE_ORDER } from '@/constants/strawberry';
import { fetchDashboard } from '@/service/api';
import { useServiceStore } from '@/store/modules/service';
import { useEcharts } from '@/hooks/common/echarts';
import { useRouterPush } from '@/hooks/common/router';

defineOptions({
  name: 'HomePage'
});

const serviceStore = useServiceStore();
const { routerPushByKey } = useRouterPush();

const dashboard = ref<Api.Strawberry.Dashboard | null>(null);
const loading = ref(false);
const loadError = ref('');

const harvest = computed(() => dashboard.value?.harvestToday || null);
const forecast = computed(() => dashboard.value?.forecast || null);
const grades = computed(() => dashboard.value?.grades || null);

/** true when the numbers come from literature coefficients, not a calibration */
const isEmpirical = computed(() => dashboard.value?.estimation.weightCalibrated === false);

const hasData = computed(() => {
  const data = dashboard.value;

  if (!data) return false;

  return data.images.today > 0 || data.videos.today > 0;
});

const hasHarvest = computed(() => harvest.value?.totalG != null);
const hasForecast = computed(() => forecast.value?.available === true);

function formatG(value: number | null | undefined) {
  if (value == null) return '—';
  return value >= 1000 ? `${(value / 1000).toFixed(2)} kg` : `${value.toFixed(1)} g`;
}

const tiles = computed(() => [
  {
    key: 'harvest',
    title: '今日可采收（估重）',
    value: hasHarvest.value ? formatG(harvest.value?.totalG) : '—',
    hint: hasHarvest.value
      ? `图片 ${formatG(harvest.value?.imagesG)} · 视频 ${formatG(harvest.value?.videosG)}`
      : '今日暂无带估重的识别结果',
    icon: 'mdi:basket-fill',
    color: getTargetColor('RP')
  },
  {
    key: 'forecast',
    title: `未来 ${forecast.value?.horizonDays ?? 14} 天预计可采（估重）`,
    value: hasForecast.value ? formatG(forecast.value?.totalG) : '—',
    hint: hasForecast.value
      ? `视频 ${forecast.value?.clips} 段 · 果实 ${forecast.value?.trackedFruits} 个`
      : forecast.value?.reason || '暂无预测',
    icon: 'mdi:chart-timeline-variant',
    color: '#e6a23c'
  },
  {
    key: 'fruits',
    title: '今日识别果实（去重）',
    value: grades.value ? `${grades.value.total.green + grades.value.total.turning + grades.value.total.ripe}` : '—',
    hint: grades.value
      ? `图片 ${grades.value.images.green + grades.value.images.turning + grades.value.images.ripe} · 视频 ${grades.value.videos.green + grades.value.videos.turning + grades.value.videos.ripe}`
      : '',
    icon: 'mdi:fruit-cherries',
    color: '#4d9b5e'
  },
  {
    key: 'results',
    title: '今日识别结果',
    value: dashboard.value ? `${dashboard.value.images.today + dashboard.value.videos.today}` : '—',
    hint: dashboard.value ? `图片 ${dashboard.value.images.today} 张 · 视频 ${dashboard.value.videos.today} 段` : '',
    icon: 'mdi:clipboard-check-outline',
    color: '#2080f0'
  }
]);

const { domRef: lineRef, updateOptions: updateLine } = useEcharts(() => ({
  tooltip: {
    trigger: 'axis',
    axisPointer: { type: 'cross' },
    valueFormatter: (value: unknown) => `${Number(value).toFixed(1)} g`
  },
  legend: {
    data: ['预计可采收量', '假设带下界', '假设带上界'],
    top: 0,
    icon: 'roundRect',
    itemWidth: 12,
    itemHeight: 8
  },
  // ECharts 6 ignores `containLabel` unless the legacy grid component is
  // registered, so the margins are explicit instead.
  grid: { left: 48, right: 16, bottom: 28, top: 36 },
  xAxis: {
    type: 'category',
    boundaryGap: false,
    data: [] as string[],
    axisLine: { lineStyle: { opacity: 0.2 } },
    axisLabel: { opacity: 0.7 }
  },
  yAxis: { type: 'value', name: 'g', splitLine: { lineStyle: { opacity: 0.12 } } },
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
    },
    {
      name: '假设带下界',
      type: 'line',
      smooth: true,
      showSymbol: false,
      color: '#e6a23c',
      lineStyle: { width: 1, type: 'dashed' },
      data: [] as number[]
    },
    {
      name: '假设带上界',
      type: 'line',
      smooth: true,
      showSymbol: false,
      color: '#e6a23c',
      lineStyle: { width: 1, type: 'dashed' },
      data: [] as number[]
    }
  ]
}));

const { domRef: pieRef, updateOptions: updatePie } = useEcharts(() => ({
  tooltip: { trigger: 'item', formatter: '{b}: {c} 个 ({d}%)' },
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
  const days = forecast.value?.days || [];

  updateLine(opts => {
    opts.xAxis.data = days.map(row => (row.day === 0 ? '今日' : `+${row.day}天`));
    opts.series[0].data = days.map(row => row.yieldG);
    opts.series[1].data = days.map(row => row.lowerG);
    opts.series[2].data = days.map(row => row.upperG);

    return opts;
  });

  const total = grades.value?.total;

  updatePie(opts => {
    opts.series[0].data = GRADE_ORDER.map(key => ({
      name: GRADE_LABELS[key],
      value: total ? total[key] : 0,
      itemStyle: { color: GRADE_COLORS[key] }
    }));

    return opts;
  });
}

watch(dashboard, updateCharts, { deep: true });

async function loadDashboard() {
  loading.value = true;
  loadError.value = '';

  const { data, error } = await fetchDashboard();

  loading.value = false;

  if (error || !data) {
    dashboard.value = null;
    loadError.value = error?.message || '读取看板失败';
    await serviceStore.check();
    return;
  }

  dashboard.value = data;
}

onMounted(() => {
  serviceStore.check();
  loadDashboard();
});
</script>

<template>
  <NSpace vertical :size="16">
    <div
      class="relative overflow-hidden rd-12px p-24px text-white"
      style="background: linear-gradient(120deg, #c2253d 0%, #e5384f 55%, #f0785a 100%)"
    >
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
      算法服务未启动（{{ serviceStore.lastError }}），本页无法读取识别结果。启动命令：
      <code>python -m uvicorn webtask.app.main:app --host 0.0.0.0 --port 8000</code>
    </NAlert>

    <NAlert v-else-if="loadError" type="error" :bordered="false" class="rd-8px">读取看板失败：{{ loadError }}</NAlert>

    <NAlert v-if="isEmpirical" type="warning" :bordered="false" class="rd-8px">
      <strong>{{ EMPIRICAL_LABEL }}</strong>
      ：本页的估重与产量数字由公开文献系数算出，未经本项目场景标定，只能当趋势参考，不可作为实测值。
      <div v-if="dashboard?.estimation.weightNote" class="mt-4px text-12px opacity-80">
        {{ dashboard.estimation.weightNote }}
      </div>
    </NAlert>

    <NAlert v-if="dashboard" type="info" :bordered="false" class="rd-8px">
      {{ dashboard.scope }}（{{ dashboard.date }}）。{{ dashboard.caveats.join('；') }}。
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
            <NTag
              v-if="isEmpirical && (tile.key === 'harvest' || tile.key === 'forecast')"
              size="small"
              type="warning"
              :bordered="false"
            >
              {{ EMPIRICAL_LABEL }}
            </NTag>
          </div>
          <div class="mt-4px text-12px opacity-60">{{ tile.hint }}</div>
        </div>
      </NGi>
    </NGrid>

    <NEmpty v-if="!loading && !hasData" description="今日还没有识别结果" class="py-60px">
      <template #extra>
        <NSpace>
          <NButton size="small" @click="routerPushByKey('detect')">去单片识别</NButton>
          <NButton size="small" @click="routerPushByKey('video')">去视频识别</NButton>
          <NButton size="small" quaternary :loading="loading" @click="loadDashboard">刷新</NButton>
        </NSpace>
      </template>
    </NEmpty>

    <NGrid v-else :x-gap="16" :y-gap="16" responsive="screen" item-responsive>
      <NGi span="24 l:16">
        <NCard :bordered="false" class="card-wrapper">
          <template #header>
            <div class="flex-y-center gap-8px">
              <span>未来 {{ forecast?.horizonDays ?? 14 }} 天预计可采收量</span>
              <NTag v-if="isEmpirical && hasForecast" size="small" type="warning" :bordered="false">
                {{ EMPIRICAL_LABEL }}
              </NTag>
            </div>
          </template>
          <template #header-extra>
            <NButton size="tiny" quaternary :loading="loading" @click="loadDashboard">刷新</NButton>
          </template>

          <NEmpty v-if="!hasForecast" :description="forecast?.reason || '暂无预测'" class="py-60px">
            <template #extra>
              <NButton size="small" @click="routerPushByKey('video')">去视频识别（填写未来平均气温）</NButton>
            </template>
          </NEmpty>
          <template v-else>
            <div ref="lineRef" class="h-300px w-full"></div>
            <div class="mt-8px text-12px opacity-60">
              按视频逐果预计成熟天数分桶累加；虚线为假设带（不是统计置信区间）。预测时采用平均气温
              {{
                forecast?.meanTempC != null ? `${forecast.meanTempC} °C` : forecast?.temperatures.join(' / ') + ' °C'
              }}。
              <template v-if="forecast && forecast.unweighedFruits > 0">
                其中 {{ forecast.unweighedFruits }} 个果实未估出重量，点估计按 0 计，上界按文献实测上限补足。
              </template>
            </div>
          </template>
        </NCard>
      </NGi>
      <NGi span="24 l:8">
        <NCard title="果实成熟度构成（赛题三档）" :bordered="false" class="card-wrapper">
          <div ref="pieRef" class="h-300px w-full"></div>
          <div v-if="grades" class="mt-8px text-12px opacity-60">
            按颜色成熟度分数切档（青果 &lt;0.25 / 转色果 &lt;0.95 / 成熟果 ≥0.95），与检测类别是两套口径；
            视频按 trackId 去重。
          </div>
        </NCard>
      </NGi>
    </NGrid>
  </NSpace>
</template>

<style scoped></style>
