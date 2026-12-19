<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue';
import type { UploadFileInfo } from 'naive-ui';
import {
  EMPIRICAL_LABEL,
  ERROR_HINTS,
  getTargetColor,
  getTargetLabel,
  GRADE_COLORS,
  GRADE_LABELS,
  GRADE_ORDER,
  TARGET_ORDER
} from '@/constants/strawberry';
import type { GradeKey } from '@/constants/strawberry';
import { createMockImageResult } from '@/utils/mock';
import { fetchDetectSingle } from '@/service/api';
import { useServiceStore } from '@/store/modules/service';

defineOptions({
  name: 'DetectPage'
});

const serviceStore = useServiceStore();

const loading = ref(false);
const result = ref<Api.Strawberry.ImageResult | null>(null);
const usedDemo = ref(false);
const activeIndex = ref<number | null>(null);

/** local preview of the picked image */
const previewUrl = ref('');
const localFileName = ref('');

const form = ref({
  filePath: '',
  imageId: 1001,
  taskId: '',
  apiConfigId: 1,
  modelVersion: ''
});

/** a handful of dataset images so the page is usable without picking a file */
const samples = [
  { label: '样本 1', path: 'dataset/images/val/02a0f159d9da12590be8a3266406782f_658.jpg' },
  { label: '样本 2', path: 'dataset/images/val/05f99526f9063bb5dbfc770aed5e0639_1.jpg' },
  { label: '样本 3', path: 'dataset/images/test/17f146c6d742a6ba7f1aa5dc44883325_2.jpg' }
];

const isSuccess = computed(() => result.value?.resultStatus === 'SUCCESS');

const errorHint = computed(() => {
  const code = result.value?.errorCode;
  return code ? ERROR_HINTS[code] || result.value?.errorMsg || '' : '';
});

const countsByCode = computed(() => {
  const map: Record<string, number> = { RP: 0, UR: 0, PD: 0 };

  (result.value?.targets || []).forEach(target => {
    map[target.targetCode] = (map[target.targetCode] || 0) + 1;
  });

  return map;
});

const summaryTiles = computed(() => [
  { key: 'RP', label: '成熟果', value: countsByCode.value.RP, color: getTargetColor('RP'), icon: 'mdi:fruit-cherries' },
  {
    key: 'UR',
    label: '未成熟果',
    value: countsByCode.value.UR,
    color: getTargetColor('UR'),
    icon: 'mdi:sprout-outline'
  },
  { key: 'PD', label: '果梗', value: countsByCode.value.PD, color: getTargetColor('PD'), icon: 'mdi:leaf' }
]);

/** competition three-tier counts; absent on demo data, which has no colour score */
const gradeCounts = computed(() => {
  const current = result.value;

  if (!current || current.greenCount == null || current.turningCount == null || current.ripeGradeCount == null) {
    return null;
  }

  return { green: current.greenCount, turning: current.turningCount, ripe: current.ripeGradeCount };
});

const gradeTotal = computed(() => {
  const counts = gradeCounts.value;

  return counts ? counts.green + counts.turning + counts.ripe : 0;
});

/** true when the weights are literature-based estimates rather than measurements */
const isEmpirical = computed(() => result.value?.weightCalibrated === false);

const yieldText = computed(() => {
  const value = result.value?.estimatedYieldG;

  return value == null ? '—' : `${value.toFixed(1)} g`;
});

const yieldBandText = computed(() => {
  const lower = result.value?.estimatedYieldLowerG;
  const upper = result.value?.estimatedYieldUpperG;

  if (lower == null || upper == null) return '';

  return `假设带 ${lower.toFixed(1)}–${upper.toFixed(1)} g`;
});

function targetWeightText(target: Api.Strawberry.Target) {
  if (target.estimatedWeightG == null) return target.weightEstimateNote ? '拒估' : '—';
  const band =
    target.weightLowerG != null && target.weightUpperG != null
      ? `（${target.weightLowerG.toFixed(1)}–${target.weightUpperG.toFixed(1)} g）`
      : '';
  return `${target.estimatedWeightG.toFixed(1)} g${band}`;
}

function gradeKeyOf(grade: Api.Strawberry.RipenessGrade): GradeKey {
  if (grade === '成熟果') return 'ripe';
  if (grade === '转色果') return 'turning';
  return 'green';
}

const harvestMeta = computed(() => {
  const status = result.value?.harvestStatus;

  if (status === '可采收') return { type: 'success' as const, text: '可采收', icon: 'mdi:basket-check-outline' };
  if (status === '暂不可采收') return { type: 'warning' as const, text: '暂不可采收', icon: 'mdi:clock-outline' };

  return { type: 'default' as const, text: '无果实', icon: 'mdi:close-circle-outline' };
});

function newTaskId() {
  return `WEB-${Date.now().toString().slice(-8)}`;
}

form.value.taskId = newTaskId();

function handleUploadChange({ file }: { file: UploadFileInfo }) {
  if (!file.file) return;

  // keep a browser-side preview; the service still needs a readable path
  if (previewUrl.value) URL.revokeObjectURL(previewUrl.value);

  previewUrl.value = URL.createObjectURL(file.file);
  localFileName.value = file.name;
  form.value.filePath = file.name;
}

async function handleDetect() {
  if (!form.value.filePath) {
    window.$message?.warning('请先选择图片或填写算法服务可读取的路径');
    return;
  }

  loading.value = true;
  activeIndex.value = null;

  const { data, error } = await fetchDetectSingle({
    traceId: `web-${Date.now()}`,
    imageId: form.value.imageId,
    imageName: localFileName.value || form.value.filePath.split('/').pop() || 'image.jpg',
    taskId: form.value.taskId,
    apiConfigId: form.value.apiConfigId,
    filePath: form.value.filePath,
    modelVersion: form.value.modelVersion || undefined
  });

  loading.value = false;

  if (error || !data) {
    // the service is unreachable: fall back to demo data so the page stays usable
    await serviceStore.check();

    if (serviceStore.isDemo) {
      result.value = createMockImageResult(Number(form.value.taskId.slice(-4)) || 7, {
        taskId: form.value.taskId,
        imageName: localFileName.value || form.value.filePath.split('/').pop()
      });
      usedDemo.value = true;
      window.$message?.warning('算法服务未启动，已切换为演示数据');
      return;
    }

    result.value = null;
    return;
  }

  usedDemo.value = false;
  result.value = data.results[0] || null;
  form.value.taskId = newTaskId();
}

function useSample(path: string) {
  form.value.filePath = path;
  localFileName.value = path.split('/').pop() || '';
  previewUrl.value = '';
  handleDetect();
}

watch(
  () => result.value?.taskId,
  () => {
    activeIndex.value = null;
  }
);

// the header status tag reads this store; probe once on entry so it does not
// stay on "检测中" while the service is in fact reachable
onMounted(() => {
  serviceStore.check();
});
</script>

<template>
  <NSpace vertical :size="16">
    <NAlert v-if="serviceStore.isDemo" type="warning" :bordered="false" class="rd-8px">
      算法服务当前不可达（{{ serviceStore.lastError }}）。识别结果将以
      <strong>演示数据</strong>
      展示，启动服务后自动恢复真实推理。
    </NAlert>

    <NGrid :x-gap="16" :y-gap="16" responsive="screen" item-responsive>
      <NGi span="24 l:8">
        <NCard title="单片识别" :bordered="false" class="card-wrapper">
          <NForm label-placement="top" :show-feedback="false">
            <NFormItem label="图片（浏览器预览）">
              <NUpload
                accept="image/*"
                :default-upload="false"
                :show-file-list="false"
                list-type="image-card"
                @change="handleUploadChange"
              >
                点击选择图片
              </NUpload>
            </NFormItem>

            <NFormItem label="算法服务可读取的文件路径" class="mt-12px">
              <NInput v-model:value="form.filePath" placeholder="dataset/images/val/xxx.jpg" clearable />
            </NFormItem>

            <div class="mt-8px flex flex-wrap items-center gap-8px">
              <span class="text-12px opacity-60">示例：</span>
              <NButton v-for="item in samples" :key="item.path" size="tiny" secondary @click="useSample(item.path)">
                {{ item.label }}
              </NButton>
            </div>

            <NGrid :cols="2" :x-gap="12" class="mt-12px">
              <NGi>
                <NFormItem label="apiConfigId">
                  <NInputNumber v-model:value="form.apiConfigId" :min="1" :show-button="false" class="w-full" />
                </NFormItem>
              </NGi>
              <NGi>
                <NFormItem label="imageId">
                  <NInputNumber v-model:value="form.imageId" :min="1" :show-button="false" class="w-full" />
                </NFormItem>
              </NGi>
            </NGrid>

            <NFormItem label="模型版本（留空使用当前加载版本）" class="mt-12px">
              <NInput
                v-model:value="form.modelVersion"
                :placeholder="serviceStore.modelVersion || 'yolov8s-v2.0.0'"
                clearable
              />
            </NFormItem>

            <NButton
              type="primary"
              block
              class="mt-20px"
              :loading="loading"
              :disabled="!form.filePath"
              @click="handleDetect"
            >
              <template #icon>
                <SvgIcon icon="mdi:magnify-scan" />
              </template>
              开始识别
            </NButton>
          </NForm>
        </NCard>
      </NGi>

      <NGi span="24 l:16">
        <NCard :bordered="false" class="card-wrapper">
          <template #header>
            <div class="flex-y-center gap-8px">
              <span>检测结果</span>
              <NTag v-if="usedDemo" size="small" type="warning" :bordered="false">演示数据</NTag>
            </div>
          </template>
          <template #header-extra>
            <NSpace v-if="isSuccess" :size="12" align="center">
              <NTag :type="harvestMeta.type" :bordered="false" round>
                <template #icon>
                  <SvgIcon :icon="harvestMeta.icon" />
                </template>
                {{ harvestMeta.text }}
              </NTag>
              <span class="text-12px opacity-60">耗时 {{ result?.costMs }} ms</span>
            </NSpace>
          </template>

          <NEmpty v-if="!result" description="选择图片后开始识别" class="py-80px" />

          <div v-else-if="!isSuccess" class="py-40px">
            <NResult status="warning" title="识别失败" :description="errorHint">
              <template #footer>
                <span class="text-12px opacity-60">错误码：{{ result.errorCode }}</span>
              </template>
            </NResult>
          </div>

          <NSpace v-else vertical :size="16">
            <DetectionCanvas
              v-if="previewUrl"
              :src="previewUrl"
              :targets="result.targets"
              :image-width="result.imageWidth"
              :image-height="result.imageHeight"
              :active-index="activeIndex"
            />

            <NGrid :cols="3" :x-gap="12" :y-gap="12" responsive="screen" item-responsive>
              <NGi v-for="tile in summaryTiles" :key="tile.key" span="3 s:1">
                <div class="rd-8px bg-[var(--layout-bg-color)] p-14px">
                  <div class="flex-y-center gap-6px">
                    <SvgIcon :icon="tile.icon" class="text-18px" :style="{ color: tile.color }" />
                    <span class="text-13px opacity-70">{{ tile.label }}</span>
                  </div>
                  <div class="mt-6px text-28px font-bold tabular-nums" :style="{ color: tile.color }">
                    {{ tile.value }}
                  </div>
                </div>
              </NGi>
            </NGrid>

            <div>
              <div class="mb-8px flex-y-center justify-between">
                <span class="text-13px font-medium">成熟度分布</span>
                <span class="text-12px opacity-60">
                  果实 {{ result.fruitCount }} 个 · 目标 {{ result.targetCount }} 个
                </span>
              </div>
              <RipenessBar
                :ripe="result.ripeCount"
                :unripe="result.unripeCount"
                :stem="result.stemCount"
                :height="12"
              />
              <div class="mt-10px flex flex-wrap gap-16px">
                <TargetLegend v-for="code in TARGET_ORDER" :key="code" :code="code" :count="countsByCode[code]" />
              </div>
            </div>

            <div v-if="gradeCounts">
              <div class="mb-8px flex-y-center justify-between">
                <span class="text-13px font-medium">赛题三档（按颜色成熟度分数切档）</span>
                <span class="text-12px opacity-60">与上面的检测类别是两套口径</span>
              </div>
              <div class="flex flex-wrap gap-20px">
                <div v-for="key in GRADE_ORDER" :key="key" class="flex-y-center gap-6px">
                  <span
                    class="inline-block h-10px w-10px rd-full"
                    :style="{ backgroundColor: GRADE_COLORS[key] }"
                  ></span>
                  <span class="text-13px opacity-80">{{ GRADE_LABELS[key] }}</span>
                  <span class="text-14px font-semibold tabular-nums" :style="{ color: GRADE_COLORS[key] }">
                    {{ gradeCounts[key] }}
                  </span>
                  <span v-if="gradeTotal" class="text-12px opacity-50">
                    {{ Math.round((gradeCounts[key] / gradeTotal) * 100) }}%
                  </span>
                </div>
              </div>
            </div>

            <div v-if="result.weightAvailable">
              <div class="mb-8px flex-y-center gap-8px">
                <span class="text-13px font-medium">可采收量估算（成熟果估重之和）</span>
                <NTag v-if="isEmpirical" size="small" type="warning" :bordered="false">{{ EMPIRICAL_LABEL }}</NTag>
                <NTag v-else size="small" type="success" :bordered="false">已标定</NTag>
              </div>
              <div class="flex items-baseline gap-10px">
                <span class="text-24px font-bold tabular-nums" :style="{ color: getTargetColor('RP') }">
                  {{ yieldText }}
                </span>
                <span class="text-12px opacity-60">{{ yieldBandText }}</span>
              </div>
              <div v-if="isEmpirical" class="mt-4px text-12px opacity-70">
                {{ result.weightEstimateNote }}
              </div>
              <div v-if="result.weightRefusedCount" class="mt-4px text-12px text-[#e6a23c]">
                {{ result.weightRefusedCount }} 个果实因估重超出文献实测上限（33.0 g）被拒估，未计入合计。
              </div>
            </div>
            <NAlert v-else-if="result.weightUnavailableReason" type="info" :bordered="false" class="rd-8px">
              估重未出数：{{ result.weightUnavailableReason }}
            </NAlert>

            <div v-if="result.targets.length" class="max-h-300px overflow-auto">
              <div class="mb-8px text-13px font-medium">目标明细</div>
              <div
                v-for="(target, index) in result.targets"
                :key="index"
                class="flex-y-center justify-between border-b border-b-[var(--layout-bg-color)] py-6px text-13px transition-colors"
                :class="activeIndex === index ? 'bg-[var(--layout-bg-color)]' : ''"
                @mouseenter="activeIndex = index"
                @mouseleave="activeIndex = null"
              >
                <div class="flex-y-center gap-8px">
                  <span
                    class="inline-block h-8px w-8px rd-full"
                    :style="{ backgroundColor: getTargetColor(target.targetCode) }"
                  ></span>
                  <span>{{ getTargetLabel(target.targetCode) }}</span>
                  <NTag
                    v-if="target.ripenessGrade"
                    size="tiny"
                    :bordered="false"
                    :color="{ color: `${GRADE_COLORS[gradeKeyOf(target.ripenessGrade)]}1f` }"
                  >
                    {{ target.ripenessGrade }}
                  </NTag>
                  <span class="text-12px opacity-50">
                    {{ target.bbox.x }}, {{ target.bbox.y }} · {{ target.bbox.width }}×{{ target.bbox.height }}
                  </span>
                </div>
                <div class="flex-y-center gap-10px">
                  <span
                    v-if="target.targetCode !== 'PD'"
                    class="tabular-nums text-12px"
                    :class="target.estimatedWeightG == null ? 'opacity-40' : 'opacity-80'"
                    :title="target.weightEstimateNote || ''"
                  >
                    {{ targetWeightText(target) }}
                    <NTag v-if="target.occluded" size="tiny" type="warning" :bordered="false">遮挡</NTag>
                  </span>
                  <span class="tabular-nums opacity-80">{{ (target.confidence * 100).toFixed(1) }}%</span>
                </div>
              </div>
            </div>
          </NSpace>
        </NCard>
      </NGi>
    </NGrid>
  </NSpace>
</template>

<style scoped></style>
