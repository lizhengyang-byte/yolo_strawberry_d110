<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue';
import type { UploadFileInfo } from 'naive-ui';
import { getTargetColor, EMPIRICAL_LABEL, GRADE_COLORS, GRADE_LABELS, GRADE_ORDER } from '@/constants/strawberry';
import { createMockVideoResult } from '@/utils/mock';
import { fetchDetectVideo } from '@/service/api';
import { useServiceStore } from '@/store/modules/service';
import { useEcharts } from '@/hooks/common/echarts';

defineOptions({
  name: 'VideoPage'
});

const serviceStore = useServiceStore();

const loading = ref(false);
const result = ref<Api.Strawberry.VideoResult | null>(null);
const usedDemo = ref(false);
const videoFile = ref<File | null>(null);
const videoPreview = ref('');
const videoName = ref('');

const form = ref({
  sampleFps: 2,
  maxFrames: 150,
  includeTargets: false,
  tracking: true,
  apiConfigId: 1,
  meanTempC: 18 as number | null,
  taskId: ''
});

form.value.taskId = `WEB-VIDEO-${Date.now().toString().slice(-6)}`;

const summary = computed(() => result.value?.summary || null);
const trackingSummary = computed(() => summary.value?.tracking || null);
const yieldForecast = computed(() => summary.value?.yieldForecast || null);

/** the forecast has numbers when at least one fruit got a day estimate */
const forecastHasNumbers = computed(() => Boolean(yieldForecast.value?.fruits?.length));

/** days exist only when a mean temperature was supplied */
const forecastHasDays = computed(() => (yieldForecast.value?.fruits || []).some(fruit => fruit.daysToRipe != null));

/** fruits sorted by days to ripe (already-ripe first), for the per-fruit list */
const forecastDays = computed(() => {
  const fruits = yieldForecast.value?.fruits || [];

  return [...fruits].sort((a, b) => (a.daysToRipe ?? 99) - (b.daysToRipe ?? 99));
});

const gradeSummary = computed(() => {
  const grades = summary.value?.grades;

  if (!grades) return null;

  return {
    unique: { green: grades.uniqueGreen, turning: grades.uniqueTurning, ripe: grades.uniqueRipe },
    detections: { green: grades.greenDetections, turning: grades.turningDetections, ripe: grades.ripeDetections }
  };
});

const isSuccess = computed(() => result.value?.resultStatus === 'SUCCESS');

const frames = computed(() => result.value?.frames || []);

const { domRef, updateOptions } = useEcharts(() => ({
  tooltip: {
    trigger: 'axis',
    axisPointer: { type: 'cross' }
  },
  legend: {
    data: ['成熟果', '未成熟果', '果梗'],
    top: 0,
    icon: 'roundRect',
    itemWidth: 12,
    itemHeight: 8
  },
  // ECharts 6 ignores `containLabel` unless the legacy grid component is
  // registered, so the margins are explicit instead.
  grid: { left: 40, right: 16, bottom: 28, top: 36 },
  xAxis: {
    type: 'category',
    boundaryGap: false,
    data: [] as string[],
    axisLine: { lineStyle: { opacity: 0.2 } },
    axisLabel: { opacity: 0.7 }
  },
  yAxis: {
    type: 'value',
    minInterval: 1,
    splitLine: { lineStyle: { opacity: 0.12 } }
  },
  series: [
    {
      name: '成熟果',
      type: 'line',
      smooth: true,
      showSymbol: false,
      color: getTargetColor('RP'),
      areaStyle: {
        color: {
          type: 'linear',
          x: 0,
          y: 0,
          x2: 0,
          y2: 1,
          colorStops: [
            { offset: 0, color: `${getTargetColor('RP')}55` },
            { offset: 1, color: `${getTargetColor('RP')}00` }
          ]
        }
      },
      data: [] as number[]
    },
    {
      name: '未成熟果',
      type: 'line',
      smooth: true,
      showSymbol: false,
      color: getTargetColor('UR'),
      areaStyle: {
        color: {
          type: 'linear',
          x: 0,
          y: 0,
          x2: 0,
          y2: 1,
          colorStops: [
            { offset: 0, color: `${getTargetColor('UR')}44` },
            { offset: 1, color: `${getTargetColor('UR')}00` }
          ]
        }
      },
      data: [] as number[]
    },
    {
      name: '果梗',
      type: 'line',
      smooth: true,
      showSymbol: false,
      color: getTargetColor('PD'),
      data: [] as number[]
    }
  ]
}));

function updateChart() {
  updateOptions(opts => {
    opts.xAxis.data = frames.value.map(frame =>
      frame.timestampMs != null ? `${(frame.timestampMs / 1000).toFixed(1)}s` : `#${frame.frameIndex}`
    );
    opts.series[0].data = frames.value.map(frame => frame.ripeCount);
    opts.series[1].data = frames.value.map(frame => frame.unripeCount);
    opts.series[2].data = frames.value.map(frame => frame.stemCount);

    return opts;
  });
}

watch(frames, updateChart, { deep: true });

function handleUploadChange({ file }: { file: UploadFileInfo }) {
  if (!file.file) return;

  if (videoPreview.value) URL.revokeObjectURL(videoPreview.value);

  videoFile.value = file.file;
  videoName.value = file.name;
  videoPreview.value = URL.createObjectURL(file.file);
}

async function handleSubmit() {
  if (!videoFile.value) {
    window.$message?.warning('请先选择视频文件');
    return;
  }

  loading.value = true;
  usedDemo.value = false;

  const data = new FormData();
  data.append('file', videoFile.value, videoName.value);
  data.append('traceId', `web-video-${Date.now()}`);
  data.append('taskId', form.value.taskId);
  data.append('apiConfigId', String(form.value.apiConfigId));
  data.append('sampleFps', String(form.value.sampleFps));
  data.append('maxFrames', String(form.value.maxFrames));
  data.append('includeTargets', String(form.value.includeTargets));
  data.append('tracking', String(form.value.tracking));
  if (form.value.meanTempC != null) {
    data.append('meanTempC', String(form.value.meanTempC));
  }

  const { data: response, error } = await fetchDetectVideo(data);

  loading.value = false;

  if (error || !response) {
    await serviceStore.check();

    if (serviceStore.isDemo) {
      result.value = createMockVideoResult(Number(form.value.taskId.slice(-3)) || 5, 24);
      usedDemo.value = true;
      window.$message?.warning('算法服务未启动，已切换为演示数据');
      return;
    }

    result.value = null;
    return;
  }

  result.value = response.results[0] || null;
  form.value.taskId = `WEB-VIDEO-${Date.now().toString().slice(-6)}`;
}

const videoInfoItems = computed(() => {
  const info = result.value?.video;

  if (!info) return [];

  return [
    { label: '分辨率', value: `${info.width} × ${info.height}` },
    { label: '原始帧率', value: info.fps ? `${info.fps} fps` : '未知' },
    { label: '时长', value: info.durationMs != null ? `${(info.durationMs / 1000).toFixed(1)} s` : '未知' },
    { label: '抽帧数', value: `${info.processedFrames} 帧` },
    { label: '实际抽帧率', value: `${info.sampleFps} fps` }
  ];
});

const harvestPercent = computed(() => Math.round((summary.value?.harvestRatio || 0) * 100));

// the header status tag reads this store; probe once on entry so it does not
// stay on "检测中" while the service is in fact reachable
onMounted(() => {
  serviceStore.check();
});
</script>

<template>
  <NSpace vertical :size="16">
    <NAlert v-if="serviceStore.isDemo" type="warning" :bordered="false" class="rd-8px">
      算法服务当前不可达，视频结果将以
      <strong>演示数据</strong>
      展示。启动服务后自动恢复真实推理。
    </NAlert>

    <NGrid :x-gap="16" :y-gap="16" responsive="screen" item-responsive>
      <NGi span="24 l:8">
        <NCard title="视频识别" :bordered="false" class="card-wrapper">
          <NForm label-placement="top" :show-feedback="false">
            <NFormItem label="视频文件">
              <NUpload accept="video/*" :default-upload="false" :show-file-list="false" @change="handleUploadChange">
                <NButton secondary block>
                  <template #icon>
                    <SvgIcon icon="mdi:video-outline" />
                  </template>
                  {{ videoName || '选择视频（mp4/avi/mov/mkv/webm）' }}
                </NButton>
              </NUpload>
            </NFormItem>

            <video
              v-if="videoPreview"
              :src="videoPreview"
              controls
              class="mt-12px max-h-220px w-full rd-8px bg-black"
            ></video>

            <NGrid :cols="2" :x-gap="12" class="mt-16px">
              <NGi>
                <NFormItem label="抽帧率 sampleFps">
                  <NInputNumber v-model:value="form.sampleFps" :min="0.1" :max="60" :step="1" class="w-full" />
                </NFormItem>
              </NGi>
              <NGi>
                <NFormItem label="最大帧数 maxFrames">
                  <NInputNumber v-model:value="form.maxFrames" :min="1" :max="5000" :step="10" class="w-full" />
                </NFormItem>
              </NGi>
            </NGrid>

            <NFormItem label="apiConfigId" class="mt-12px">
              <NInputNumber v-model:value="form.apiConfigId" :min="1" :show-button="false" class="w-full" />
            </NFormItem>

            <NFormItem label="未来平均气温 meanTempC（°C）" class="mt-12px">
              <NInputNumber
                v-model:value="form.meanTempC"
                :min="-10"
                :max="45"
                :step="0.5"
                placeholder="产量预测需要，可留空"
                class="w-full"
              />
            </NFormItem>

            <div class="mt-12px flex flex-col gap-8px">
              <NSwitch v-model:value="form.tracking">
                <template #checked>启用 ByteTrack 跟踪去重</template>
                <template #unchecked>关闭跟踪（仅逐帧检测）</template>
              </NSwitch>
              <NSwitch v-model:value="form.includeTargets">
                <template #checked>返回逐帧目标明细</template>
                <template #unchecked>仅返回计数（数据量更小）</template>
              </NSwitch>
            </div>

            <NAlert v-if="form.tracking && form.sampleFps < 5" type="info" :bordered="false" class="mt-12px rd-8px">
              跟踪对抽帧率敏感，建议 sampleFps ≥ 5 以获得稳定的去重结果。
            </NAlert>

            <NButton
              type="primary"
              block
              class="mt-20px"
              :loading="loading"
              :disabled="!videoFile"
              @click="handleSubmit"
            >
              <template #icon>
                <SvgIcon icon="mdi:movie-open-check-outline" />
              </template>
              上传并识别
            </NButton>
          </NForm>
        </NCard>
      </NGi>

      <NGi span="24 l:16">
        <NCard :bordered="false" class="card-wrapper">
          <template #header>
            <div class="flex-y-center gap-8px">
              <span>识别汇总</span>
              <NTag v-if="usedDemo" size="small" type="warning" :bordered="false">演示数据</NTag>
            </div>
          </template>
          <template #header-extra>
            <span v-if="isSuccess" class="text-12px opacity-60">耗时 {{ result?.costMs }} ms</span>
          </template>

          <NEmpty v-if="!result" description="上传视频后查看逐帧曲线与汇总" class="py-80px" />

          <NResult
            v-else-if="!isSuccess"
            status="warning"
            title="视频识别失败"
            :description="result.errorMsg || result.errorCode || ''"
          />

          <NSpace v-else vertical :size="18">
            <div class="flex flex-wrap gap-12px">
              <div
                v-for="item in videoInfoItems"
                :key="item.label"
                class="rd-6px bg-[var(--layout-bg-color)] px-12px py-8px"
              >
                <div class="text-12px opacity-60">{{ item.label }}</div>
                <div class="mt-2px text-14px font-medium tabular-nums">{{ item.value }}</div>
              </div>
            </div>

            <NGrid :cols="4" :x-gap="12" :y-gap="12" responsive="screen" item-responsive>
              <NGi span="2 s:1">
                <div class="rd-8px bg-[var(--layout-bg-color)] p-14px">
                  <div class="text-13px opacity-70">去重果实（跟踪）</div>
                  <div class="mt-6px text-28px font-bold tabular-nums">
                    {{ trackingSummary ? trackingSummary.uniqueFruits : '—' }}
                  </div>
                  <div v-if="trackingSummary" class="mt-2px text-12px opacity-50">
                    成熟 {{ trackingSummary.uniqueRipe }} · 未熟 {{ trackingSummary.uniqueUnripe }}
                  </div>
                </div>
              </NGi>
              <NGi span="2 s:1">
                <div class="rd-8px bg-[var(--layout-bg-color)] p-14px">
                  <div class="text-13px opacity-70">单帧最多果实</div>
                  <div class="mt-6px text-28px font-bold tabular-nums">{{ summary?.maxFruitsInFrame }}</div>
                  <div class="mt-2px text-12px opacity-50">平均 {{ summary?.avgFruitsPerFrame }} / 帧</div>
                </div>
              </NGi>
              <NGi span="2 s:1">
                <div class="rd-8px bg-[var(--layout-bg-color)] p-14px">
                  <div class="text-13px opacity-70">可采收帧占比</div>
                  <div class="mt-6px text-28px font-bold tabular-nums text-[#4d9b5e]">{{ harvestPercent }}%</div>
                  <div class="mt-2px text-12px opacity-50">
                    {{ summary?.harvestFrames }} / {{ summary?.processedFrames }} 帧
                  </div>
                </div>
              </NGi>
              <NGi span="2 s:1">
                <div class="rd-8px bg-[var(--layout-bg-color)] p-14px">
                  <div class="text-13px opacity-70">累计检测数</div>
                  <div class="mt-6px text-28px font-bold tabular-nums">{{ summary?.totalDetections }}</div>
                  <div class="mt-2px text-12px opacity-50">逐帧累计，非去重</div>
                </div>
              </NGi>
            </NGrid>

            <div v-if="trackingSummary">
              <div class="mb-8px text-13px font-medium">跟踪去重明细</div>
              <div class="flex flex-wrap gap-20px">
                <span class="text-13px opacity-70">
                  轨迹总数
                  <strong class="tabular-nums">{{ trackingSummary.totalTracks }}</strong>
                </span>
                <span class="text-13px opacity-70">
                  果梗
                  <strong class="tabular-nums">{{ trackingSummary.uniqueStems }}</strong>
                </span>
                <span class="text-13px opacity-70">
                  未关联轨迹的检测
                  <strong class="tabular-nums">{{ trackingSummary.untrackedDetections }}</strong>
                </span>
                <span class="text-13px opacity-50">跟踪器 {{ trackingSummary.tracker }}</span>
              </div>
            </div>

            <div v-if="yieldForecast">
              <div class="mb-8px flex-y-center gap-8px">
                <span class="text-13px font-medium">短期产量预测</span>
                <NTag
                  v-if="forecastHasNumbers && !yieldForecast.calibrated"
                  size="small"
                  type="warning"
                  :bordered="false"
                >
                  {{ EMPIRICAL_LABEL }}
                </NTag>
                <NTag v-else-if="forecastHasNumbers" size="small" type="success" :bordered="false">已标定</NTag>
              </div>

              <NAlert v-if="!forecastHasNumbers" type="warning" :bordered="false" class="mb-8px rd-8px">
                预测未出数：{{ yieldForecast.reason }}
                <div class="mt-4px text-12px opacity-70">
                  已跟踪到 {{ yieldForecast.trackedFruits }} 个果实，但当前模式下不输出天数与产量。
                </div>
              </NAlert>

              <template v-else>
                <div class="flex flex-wrap gap-20px">
                  <span class="text-13px opacity-70">
                    当前可采
                    <strong class="tabular-nums">{{ yieldForecast.ripeNow }}</strong>
                  </span>
                  <span v-if="forecastHasDays" class="text-13px opacity-70">
                    {{ yieldForecast.horizonDays }} 天内可采
                    <strong class="tabular-nums">{{ yieldForecast.readyWithinHorizon }}</strong>
                  </span>
                  <span class="text-13px opacity-70">
                    预计产量
                    <strong class="tabular-nums">
                      {{
                        yieldForecast.projectedYieldG != null
                          ? `${yieldForecast.projectedYieldG.toFixed(1)} g`
                          : '未出数'
                      }}
                    </strong>
                    <span
                      v-if="yieldForecast.projectedYieldLowerG != null && yieldForecast.projectedYieldUpperG != null"
                      class="text-12px opacity-60"
                    >
                      （假设带 {{ yieldForecast.projectedYieldLowerG.toFixed(1) }}–{{
                        yieldForecast.projectedYieldUpperG.toFixed(1)
                      }}
                      g）
                    </span>
                  </span>
                  <span v-if="yieldForecast.dailyGdd != null" class="text-13px opacity-50">
                    日积温 {{ yieldForecast.dailyGdd.toFixed(1) }} °C·d
                  </span>
                </div>

                <NAlert v-if="!yieldForecast.calibrated" type="warning" :bordered="false" class="mt-8px rd-8px">
                  {{ yieldForecast.note }}
                </NAlert>
                <NAlert v-if="yieldForecast.reason" type="info" :bordered="false" class="mt-8px rd-8px">
                  {{ yieldForecast.reason }}
                </NAlert>
                <NAlert v-if="yieldForecast.yieldIsPartial" type="info" :bordered="false" class="mt-8px rd-8px">
                  总重只含已估出重量的果实；{{ yieldForecast.excludedFruits }} 个果实未估出重量，点估计按 0
                  计，上界按文献实测上限补足。
                </NAlert>
                <NAlert v-if="yieldForecast.extrapolated" type="warning" :bordered="false" class="mt-8px rd-8px">
                  气温超出覆盖范围，预测为外推结果，仅供参考。
                </NAlert>

                <div v-if="forecastDays.length" class="mt-10px max-h-220px overflow-auto">
                  <div class="mb-6px text-12px opacity-60">逐果预测（按 trackId 去重；果重取各帧观测的中位数）</div>
                  <div
                    v-for="(fruit, index) in forecastDays"
                    :key="fruit.trackId ?? index"
                    class="flex flex-wrap items-center justify-between gap-12px border-b border-b-[var(--layout-bg-color)] py-6px text-13px"
                  >
                    <span class="opacity-70">#{{ fruit.trackId }} · 成熟度 {{ fruit.ripeness.toFixed(2) }}</span>
                    <span class="tabular-nums">
                      {{
                        fruit.daysToRipe === 0
                          ? '已成熟'
                          : fruit.daysToRipe == null
                            ? '无法预测天数'
                            : `${fruit.daysToRipe.toFixed(1)} 天后`
                      }}
                      <span
                        v-if="fruit.daysToRipeLower != null && fruit.daysToRipeUpper != null && fruit.daysToRipe !== 0"
                        class="text-12px opacity-50"
                      >
                        （{{ fruit.daysToRipeLower.toFixed(1) }}–{{ fruit.daysToRipeUpper.toFixed(1) }}）
                      </span>
                      <span class="ml-10px opacity-70">
                        {{ fruit.weightG != null ? `${fruit.weightG.toFixed(1)} g` : '未估重' }}
                      </span>
                    </span>
                  </div>
                </div>
              </template>
            </div>

            <div v-if="gradeSummary">
              <div class="mb-8px text-13px font-medium">赛题三档统计（按颜色成熟度分数切档）</div>
              <div class="flex flex-wrap gap-20px">
                <div v-for="key in GRADE_ORDER" :key="key" class="flex-y-center gap-6px">
                  <span
                    class="inline-block h-10px w-10px rd-full"
                    :style="{ backgroundColor: GRADE_COLORS[key] }"
                  ></span>
                  <span class="text-13px opacity-80">{{ GRADE_LABELS[key] }}</span>
                  <span class="text-14px font-semibold tabular-nums" :style="{ color: GRADE_COLORS[key] }">
                    {{ gradeSummary.unique[key] }}
                  </span>
                  <span class="text-12px opacity-50">去重 · 逐帧 {{ gradeSummary.detections[key] }}</span>
                </div>
              </div>
              <div class="mt-4px text-12px opacity-60">
                与上面的检测类别是两套口径；未启用跟踪时无法跨帧去重，去重数为 0。
              </div>
            </div>

            <div>
              <div class="mb-8px text-13px font-medium">逐帧计数曲线</div>
              <div ref="domRef" class="h-300px w-full"></div>
            </div>

            <NAlert type="info" :bordered="false" class="rd-8px">
              跟踪去重只在单段视频内有效：镜头绕回或跨视频会重复计数，
              <code>unique*</code>
              不等于全棚唯一果实数。
            </NAlert>
          </NSpace>
        </NCard>
      </NGi>
    </NGrid>
  </NSpace>
</template>

<style scoped></style>
