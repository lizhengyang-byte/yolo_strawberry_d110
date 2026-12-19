<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue';
import type { DataTableColumns } from 'naive-ui';
import { getTargetColor } from '@/constants/strawberry';
import {
  createMockForecastDatasets,
  createMockForecastModelTypes,
  createMockForecastModels,
  createMockForecastPrediction
} from '@/utils/mock';
import {
  fetchForecastDatasets,
  fetchForecastImport,
  fetchForecastImportCsv,
  fetchForecastModelTypes,
  fetchForecastModels,
  fetchForecastPredict,
  fetchForecastTrain
} from '@/service/api';
import { useServiceStore } from '@/store/modules/service';
import { useEcharts } from '@/hooks/common/echarts';

defineOptions({
  name: 'ForecastPage'
});

const serviceStore = useServiceStore();
const isDemo = computed(() => serviceStore.isDemo);

const RP = getTargetColor('RP');

// ------------------------------------------------------------------ 导入
const importMode = ref<'csv' | 'json'>('csv');
const importForm = ref({
  name: '',
  dateColumn: 'date',
  targetColumn: 'yield',
  featureColumns: 'temp',
  csvText: '',
  jsonText: ''
});

const importing = ref(false);

// ------------------------------------------------------------------ 数据
const datasets = ref<Api.Strawberry.ForecastDataset[]>([]);
const modelTypes = ref<Api.Strawberry.ForecastModelType[]>([]);
const models = ref<Api.Strawberry.ForecastModel[]>([]);
const selectedDatasetId = ref<string | null>(null);
const selectedModelId = ref<string | null>(null);
const currentModel = ref<Api.Strawberry.ForecastModel | null>(null);

const trainForm = ref({ model: 'ridge', lags: 3, testRatio: 0.2 });
const predictForm = ref({
  mode: 'horizon' as 'horizon' | 'scenario',
  horizon: 14,
  futureFeaturesText: '',
  scenarioText: ''
});

const training = ref(false);
const predicting = ref(false);
const prediction = ref<Api.Strawberry.ForecastPrediction | null>(null);

const datasetOptions = computed(() =>
  datasets.value.map(d => ({
    label: `${d.name}（${d.rowCount} 行 · ${d.frequency || '?'}）`,
    value: d.datasetId
  }))
);

const modelTypeOptions = computed(() =>
  modelTypes.value.map(m => ({
    label: `${m.label}（${m.model}）`,
    value: m.model
  }))
);

const modelOptions = computed(() =>
  models.value.map(m => ({
    label: `${m.modelLabel} · R² ${m.metrics.r2.toFixed(3)} · ${m.trainedAt.slice(0, 16).replace('T', ' ')}`,
    value: m.modelId
  }))
);

// ------------------------------------------------------------------ 图表
const { domRef, updateOptions } = useEcharts(() => ({
  tooltip: { trigger: 'axis', axisPointer: { type: 'cross' } },
  legend: { data: ['预测值', '区间上界', '区间下界'], top: 0, icon: 'roundRect', itemWidth: 12, itemHeight: 8 },
  // ECharts 6 ignores `containLabel` unless the legacy grid component is
  // registered, so the margins are explicit instead.
  grid: { left: 56, right: 16, bottom: 28, top: 36 },
  xAxis: {
    type: 'category',
    boundaryGap: false,
    data: [] as string[],
    axisLine: { lineStyle: { opacity: 0.2 } },
    axisLabel: { opacity: 0.7 }
  },
  yAxis: {
    type: 'value',
    splitLine: { lineStyle: { opacity: 0.12 } }
  },
  series: [
    {
      name: '预测值',
      type: 'line',
      smooth: true,
      symbolSize: 6,
      color: RP,
      lineStyle: { width: 3 },
      data: [] as number[]
    },
    {
      name: '区间上界',
      type: 'line',
      smooth: true,
      symbol: 'none',
      color: `${RP}88`,
      lineStyle: { type: 'dashed', width: 1 },
      data: [] as number[]
    },
    {
      name: '区间下界',
      type: 'line',
      smooth: true,
      symbol: 'none',
      color: `${RP}88`,
      lineStyle: { type: 'dashed', width: 1 },
      data: [] as number[]
    }
  ]
}));

function updateChart() {
  const rows = prediction.value?.predictions || [];

  updateOptions(opts => {
    opts.xAxis.data = rows.map(row => row.date);
    opts.series[0].data = rows.map(row => row.value);
    opts.series[1].data = rows.map(row => row.upper);
    opts.series[2].data = rows.map(row => row.lower);

    return opts;
  });
}

watch(prediction, updateChart, { deep: true });

// ------------------------------------------------------------------ 数据加载
function loadDemo() {
  modelTypes.value = createMockForecastModelTypes();
  datasets.value = createMockForecastDatasets();
  models.value = createMockForecastModels();
  selectedDatasetId.value = datasets.value[0]?.datasetId ?? null;
  selectedModelId.value = models.value[0]?.modelId ?? null;
  currentModel.value = models.value[0] ?? null;
  prediction.value = createMockForecastPrediction(20, predictForm.value.horizon);
}

async function loadModelTypes() {
  const { data } = await fetchForecastModelTypes();
  if (data) modelTypes.value = data.models || [];
}

async function loadDatasets() {
  const { data } = await fetchForecastDatasets();
  if (!data) return;

  datasets.value = data.datasets || [];
  if (!selectedDatasetId.value && datasets.value.length) {
    selectedDatasetId.value = datasets.value[0].datasetId;
  }
}

async function loadModels() {
  const { data } = await fetchForecastModels();
  if (!data) return;

  models.value = data.models || [];
  if (!selectedModelId.value && models.value.length) {
    selectedModelId.value = models.value[0].modelId;
    currentModel.value = models.value[0];
  }
}

async function refreshAll() {
  await serviceStore.check();

  if (serviceStore.isDemo) {
    loadDemo();
    return;
  }

  await Promise.all([loadModelTypes(), loadDatasets(), loadModels()]);
}

watch(selectedModelId, id => {
  const matched = models.value.find(model => model.modelId === id);
  if (matched) currentModel.value = matched;
});

onMounted(refreshAll);

// ------------------------------------------------------------------ 动作
function splitFeatureColumns() {
  return importForm.value.featureColumns
    .split(',')
    .map(column => column.trim())
    .filter(Boolean);
}

function fillSampleData() {
  const rows = ['date,yield,temp'];
  const jsonRows: Record<string, unknown>[] = [];
  const start = new Date('2024-01-01');

  for (let i = 0; i < 60; i += 1) {
    const day = new Date(start);
    day.setDate(start.getDate() + i);
    const doy = i + 1;
    const season = Math.sin((2 * Math.PI * doy) / 365.25);
    const temp = Number((15 + 12 * season + (Math.random() * 4 - 2)).toFixed(2));
    const yieldValue = Number((100 + 60 * season + 0.3 * i + 8 * (temp - 15) + (Math.random() * 8 - 4)).toFixed(2));
    const dateText = day.toISOString().slice(0, 10);

    rows.push(`${dateText},${yieldValue},${temp}`);
    jsonRows.push({ date: dateText, yield: yieldValue, temp });
  }

  importForm.value.csvText = rows.join('\n');
  importForm.value.jsonText = JSON.stringify(jsonRows, null, 2);
}

async function handleImport() {
  if (isDemo.value) {
    const dataset = createMockForecastDatasets()[0];
    datasets.value = [dataset, ...datasets.value.filter(item => item.datasetId !== dataset.datasetId)];
    selectedDatasetId.value = dataset.datasetId;
    window.$message?.info('演示模式：已使用模拟数据集');
    return;
  }

  const base = {
    name: importForm.value.name,
    dateColumn: importForm.value.dateColumn,
    targetColumn: importForm.value.targetColumn,
    featureColumns: splitFeatureColumns()
  };

  importing.value = true;
  let data: Api.Strawberry.ForecastDataset | null = null;
  let error;
  if (importMode.value === 'csv') {
    ({ data, error } = await fetchForecastImportCsv({ ...base, content: importForm.value.csvText }));
  } else {
    let rows: Record<string, unknown>[];
    try {
      rows = JSON.parse(importForm.value.jsonText);
    } catch {
      window.$message?.error('JSON 格式错误，请检查行数组');
      importing.value = false;
      return;
    }
    ({ data, error } = await fetchForecastImport({ ...base, rows }));
  }
  importing.value = false;

  if (error || !data) return;

  window.$message?.success(`数据集导入成功：${data.name}（${data.rowCount} 行）`);
  await loadDatasets();
  selectedDatasetId.value = data.datasetId;
}

async function handleTrain() {
  if (!selectedDatasetId.value) {
    window.$message?.warning('请先导入或选择数据集');
    return;
  }

  if (isDemo.value) {
    const model = createMockForecastModels()[0];
    models.value = [model, ...models.value.filter(item => item.modelId !== model.modelId)];
    selectedModelId.value = model.modelId;
    currentModel.value = model;
    window.$message?.info('演示模式：已生成模拟模型');
    return;
  }

  training.value = true;
  const { data, error } = await fetchForecastTrain({
    datasetId: selectedDatasetId.value,
    model: trainForm.value.model,
    lags: trainForm.value.lags,
    testRatio: trainForm.value.testRatio
  });
  training.value = false;

  if (error || !data) return;

  window.$message?.success(`模型训练完成：R² = ${data.metrics.r2.toFixed(3)}`);
  currentModel.value = data;
  selectedModelId.value = data.modelId;
  await loadModels();
  selectedModelId.value = data.modelId;
  currentModel.value = data;
}

function parseFutureFeatures(text: string): Record<string, unknown> | undefined {
  if (!text.trim()) return undefined;

  const result: Record<string, unknown> = {};
  for (const part of text.split(',')) {
    const [key, ...rest] = part.split('=');
    const column = key.trim();
    const raw = rest.join('=').trim();
    if (!column || raw === '') continue;
    const num = Number(raw);
    result[column] = Number.isNaN(num) ? raw : num;
  }

  return Object.keys(result).length ? result : undefined;
}

async function handlePredict() {
  if (!selectedModelId.value) {
    window.$message?.warning('请先训练或选择模型');
    return;
  }

  if (isDemo.value) {
    prediction.value = createMockForecastPrediction(Date.now() % 997, predictForm.value.horizon || 14);
    window.$message?.info('演示模式：已生成模拟预测');
    return;
  }

  const payload: Api.Strawberry.ForecastPredictRequest = {
    modelId: selectedModelId.value,
    mode: predictForm.value.mode
  };

  if (predictForm.value.mode === 'horizon') {
    payload.horizon = predictForm.value.horizon;
    payload.futureFeatures = parseFutureFeatures(predictForm.value.futureFeaturesText);
  } else {
    try {
      payload.futureRows = JSON.parse(predictForm.value.scenarioText);
    } catch {
      window.$message?.error('scenario 的 JSON 格式错误');
      return;
    }
  }

  predicting.value = true;
  const { data, error } = await fetchForecastPredict(payload);
  predicting.value = false;

  if (error || !data) return;
  prediction.value = data;
}

// ------------------------------------------------------------------ 结果派生
const metricItems = computed(() => {
  const model = currentModel.value;
  if (!model) return [];

  return [
    { label: 'R²', value: model.metrics.r2.toFixed(3), hint: '越接近 1 越好' },
    { label: 'RMSE', value: model.metrics.rmse.toFixed(2), hint: '均方根误差' },
    { label: 'MAE', value: model.metrics.mae.toFixed(2), hint: '平均绝对误差' },
    {
      label: 'MAPE',
      value: model.metrics.mape != null ? `${model.metrics.mape.toFixed(1)}%` : '—',
      hint: '平均百分比误差'
    },
    { label: '训练 / 测试', value: `${model.nTrain} / ${model.nTest}`, hint: `滞后 ${model.lags} 阶` }
  ];
});

const hasAssumed = computed(() =>
  (prediction.value?.assumedFeatures || []).some(features => Object.keys(features).length > 0)
);

const predictionColumns = computed<DataTableColumns<Record<string, unknown>>>(() => {
  const first = prediction.value?.predictions[0];
  if (!first) return [];

  const featureKeys = Object.keys(first).filter(key => !['date', 'value', 'lower', 'upper'].includes(key));

  return [
    { title: '日期', key: 'date', width: 110 },
    { title: '预测值', key: 'value' },
    { title: '下界', key: 'lower' },
    { title: '上界', key: 'upper' },
    ...featureKeys.map(key => ({ title: key, key }))
  ];
});

const predictionRows = computed(() =>
  (prediction.value?.predictions || []).map(row => {
    const mapped: Record<string, unknown> = {
      date: row.date,
      value: Number(row.value).toFixed(2),
      lower: Number(row.lower).toFixed(2),
      upper: Number(row.upper).toFixed(2)
    };
    for (const [key, value] of Object.entries(row)) {
      if (['date', 'value', 'lower', 'upper'].includes(key)) continue;
      mapped[key] = typeof value === 'number' ? Number(value.toFixed(2)) : value;
    }
    return mapped;
  })
);
</script>

<template>
  <NSpace vertical :size="16">
    <NAlert v-if="isDemo" type="warning" :bordered="false" class="rd-8px">
      算法服务当前不可达，本页以
      <strong>演示数据</strong>
      展示导入 → 训练 → 预测的完整流程。启动服务后自动恢复真实回归。
    </NAlert>

    <NAlert v-else type="info" :bordered="false" class="rd-8px">
      通用历史数据回归预测：导入自定义字段的历史数据（CSV / JSON）→ 选定机器学习模型拟合 →
      预测未来。模型与数据集持久化到算法服务端，重启不丢失。
    </NAlert>

    <NGrid :x-gap="16" :y-gap="16" responsive="screen" item-responsive>
      <NGi span="24 l:9">
        <NSpace vertical :size="16">
          <NCard title="① 导入历史数据" :bordered="false" class="card-wrapper">
            <template #header-extra>
              <NButton size="tiny" quaternary @click="fillSampleData">填入示例数据（60 行）</NButton>
            </template>

            <NForm label-placement="top" :show-feedback="false">
              <NFormItem label="数据格式">
                <NRadioGroup v-model:value="importMode" size="small">
                  <NRadioButton value="csv">CSV 文本</NRadioButton>
                  <NRadioButton value="json">JSON 行数组</NRadioButton>
                </NRadioGroup>
              </NFormItem>

              <NGrid :cols="2" :x-gap="12">
                <NGi span="2 s:1">
                  <NFormItem label="数据集名称">
                    <NInput v-model:value="importForm.name" placeholder="可留空，自动生成" />
                  </NFormItem>
                </NGi>
                <NGi span="2 s:1">
                  <NFormItem label="日期列名">
                    <NInput v-model:value="importForm.dateColumn" placeholder="date" />
                  </NFormItem>
                </NGi>
                <NGi span="2 s:1">
                  <NFormItem label="目标列（产量）">
                    <NInput v-model:value="importForm.targetColumn" placeholder="yield" />
                  </NFormItem>
                </NGi>
                <NGi span="2 s:1">
                  <NFormItem label="特征列（逗号分隔）">
                    <NInput v-model:value="importForm.featureColumns" placeholder="temp,humidity" />
                  </NFormItem>
                </NGi>
              </NGrid>

              <NFormItem :label="importMode === 'csv' ? 'CSV 内容（含表头）' : 'JSON 行数组'">
                <NInput
                  v-if="importMode === 'csv'"
                  v-model:value="importForm.csvText"
                  type="textarea"
                  :rows="7"
                  placeholder="date,yield,temp&#10;2024-01-01,12.4,18.2"
                />
                <NInput
                  v-else
                  v-model:value="importForm.jsonText"
                  type="textarea"
                  :rows="7"
                  placeholder='[{"date":"2024-01-01","yield":12.4,"temp":18.2}]'
                />
              </NFormItem>

              <NButton type="primary" block :loading="importing" @click="handleImport">
                <template #icon>
                  <SvgIcon icon="mdi:database-import-outline" />
                </template>
                导入数据
              </NButton>
            </NForm>
          </NCard>

          <NCard title="② 训练模型" :bordered="false" class="card-wrapper">
            <NForm label-placement="top" :show-feedback="false">
              <NFormItem label="数据集">
                <NSelect
                  v-model:value="selectedDatasetId"
                  :options="datasetOptions"
                  filterable
                  placeholder="选择一个已导入的数据集"
                />
              </NFormItem>

              <NFormItem label="回归模型">
                <NSelect v-model:value="trainForm.model" :options="modelTypeOptions" placeholder="选择模型" />
              </NFormItem>

              <NGrid :cols="2" :x-gap="12">
                <NGi>
                  <NFormItem label="滞后阶数 lags">
                    <NInputNumber v-model:value="trainForm.lags" :min="0" :max="20" :step="1" class="w-full" />
                  </NFormItem>
                </NGi>
                <NGi>
                  <NFormItem label="测试占比 testRatio">
                    <NInputNumber
                      v-model:value="trainForm.testRatio"
                      :min="0.05"
                      :max="0.5"
                      :step="0.05"
                      class="w-full"
                    />
                  </NFormItem>
                </NGi>
              </NGrid>

              <NButton
                type="primary"
                secondary
                block
                :loading="training"
                :disabled="!selectedDatasetId"
                @click="handleTrain"
              >
                <template #icon>
                  <SvgIcon icon="mdi:brain" />
                </template>
                训练模型
              </NButton>
            </NForm>
          </NCard>

          <NCard title="③ 预测" :bordered="false" class="card-wrapper">
            <NForm label-placement="top" :show-feedback="false">
              <NFormItem label="已训练模型">
                <NSelect
                  v-model:value="selectedModelId"
                  :options="modelOptions"
                  filterable
                  placeholder="选择一个已训练的模型"
                />
              </NFormItem>

              <NFormItem label="预测模式">
                <NRadioGroup v-model:value="predictForm.mode" size="small">
                  <NRadioButton value="horizon">按周期（horizon）</NRadioButton>
                  <NRadioButton value="scenario">显式未来行（scenario）</NRadioButton>
                </NRadioGroup>
              </NFormItem>

              <template v-if="predictForm.mode === 'horizon'">
                <NFormItem label="预测期数">
                  <NInputNumber v-model:value="predictForm.horizon" :min="1" :max="365" :step="1" class="w-full" />
                </NFormItem>
                <NFormItem label="未来特征值（可选，key=value 逗号分隔）">
                  <NInput v-model:value="predictForm.futureFeaturesText" placeholder="temp=20,humidity=80" />
                </NFormItem>
              </template>

              <NFormItem v-else label="未来行 JSON 数组（日期须晚于历史最后日期）">
                <NInput
                  v-model:value="predictForm.scenarioText"
                  type="textarea"
                  :rows="4"
                  placeholder='[{"date":"2024-04-01","temp":20}]'
                />
              </NFormItem>

              <NButton type="primary" block :loading="predicting" :disabled="!selectedModelId" @click="handlePredict">
                <template #icon>
                  <SvgIcon icon="mdi:chart-line" />
                </template>
                预测
              </NButton>
            </NForm>
          </NCard>
        </NSpace>
      </NGi>

      <NGi span="24 l:15">
        <NSpace vertical :size="16">
          <NCard v-if="currentModel" :bordered="false" class="card-wrapper">
            <template #header>
              <div class="flex-y-center gap-8px">
                <span>模型评估</span>
                <NTag size="small" type="success" :bordered="false">{{ currentModel.modelLabel }}</NTag>
                <NTag v-if="currentModel.metrics.smallTestSet" size="small" type="warning" :bordered="false">
                  测试集较小，指标仅供参考
                </NTag>
              </div>
            </template>

            <NGrid :cols="5" :x-gap="12" :y-gap="12" responsive="screen" item-responsive>
              <NGi v-for="item in metricItems" :key="item.label" span="2 s:1">
                <div class="rd-8px bg-[var(--layout-bg-color)] p-14px">
                  <div class="text-13px opacity-70">{{ item.label }}</div>
                  <div class="mt-6px text-22px font-bold tabular-nums">{{ item.value }}</div>
                  <div class="mt-2px text-12px opacity-50">{{ item.hint }}</div>
                </div>
              </NGi>
            </NGrid>
          </NCard>

          <NCard :bordered="false" class="card-wrapper">
            <template #header>
              <div class="flex-y-center gap-8px">
                <span>预测结果</span>
                <NTag v-if="prediction" size="small" :bordered="false">
                  {{ prediction.mode === 'horizon' ? '按周期' : '显式场景' }}
                </NTag>
              </div>
            </template>
            <template #header-extra>
              <span v-if="prediction" class="text-12px opacity-60">残差标准差 {{ prediction.residualStd }}</span>
            </template>

            <template v-if="prediction">
              <NAlert v-if="prediction.extrapolated" type="info" :bordered="false" class="mb-8px rd-8px">
                预测日期超出历史范围，为外推结果，仅供参考。
              </NAlert>
              <NAlert v-if="hasAssumed" type="warning" :bordered="false" class="mb-8px rd-8px">
                部分特征未显式提供，已用最近观测值回填并在下方表格中标记，不保证其真实性。
              </NAlert>

              <div class="relative h-320px w-full">
                <div ref="domRef" class="h-320px w-full"></div>
              </div>

              <div class="mt-12px max-h-320px overflow-auto">
                <NDataTable
                  :columns="predictionColumns"
                  :data="predictionRows"
                  size="small"
                  :bordered="false"
                  :scroll-x="predictionColumns.length * 120"
                />
              </div>
            </template>

            <NEmpty v-else description="导入数据 → 训练模型 → 预测后，这里展示预测曲线与区间" class="py-60px" />
          </NCard>
        </NSpace>
      </NGi>
    </NGrid>
  </NSpace>
</template>

<style scoped></style>
