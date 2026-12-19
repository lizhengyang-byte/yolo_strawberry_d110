<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue';
import type { UploadFileInfo } from 'naive-ui';
import { ERROR_HINTS, getTargetColor } from '@/constants/strawberry';
import { createMockImageResult } from '@/utils/mock';
import { fetchDebugResult, fetchDetectBatch } from '@/service/api';
import { useServiceStore } from '@/store/modules/service';

defineOptions({
  name: 'BatchPage'
});

interface BatchTaskRow {
  taskId: string;
  imageId: number;
  imageName: string;
  filePath: string;
  status: 'pending' | 'running' | 'success' | 'failed';
  result?: Api.Strawberry.ImageResult;
}

const serviceStore = useServiceStore();

const rows = ref<BatchTaskRow[]>([]);
const submitting = ref(false);
const batchName = ref('');
const batchId = ref<number>(9001);
const apiConfigId = ref(1);
const concurrency = ref(2);
const usedDemo = ref(false);

let pollTimer: ReturnType<typeof setInterval> | null = null;

const batchStatus = computed(() => {
  if (!rows.value.length) return 'idle';

  if (rows.value.some(row => row.status === 'pending' || row.status === 'running')) return 'running';

  return rows.value.every(row => row.status === 'success') ? 'completed' : 'partial';
});

const progress = computed(() => {
  if (!rows.value.length) return 0;

  const done = rows.value.filter(row => row.status === 'success' || row.status === 'failed').length;

  return Math.round((done / rows.value.length) * 100);
});

const stats = computed(() => {
  const done = rows.value.filter(row => row.status === 'success');
  const failed = rows.value.filter(row => row.status === 'failed');

  return {
    total: rows.value.length,
    success: done.length,
    failed: failed.length,
    ripe: done.reduce((sum, row) => sum + (row.result?.ripeCount || 0), 0),
    unripe: done.reduce((sum, row) => sum + (row.result?.unripeCount || 0), 0),
    stem: done.reduce((sum, row) => sum + (row.result?.stemCount || 0), 0)
  };
});

function stopPolling() {
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
}

/** add local files as pending rows; the service reads them by path */
function handleUploadChange({ fileList }: { fileList: UploadFileInfo[] }) {
  fileList.forEach(file => {
    if (!file.file) return;

    const exists = rows.value.some(row => row.imageName === file.name);

    if (exists) return;

    rows.value.push({
      taskId: `WEB-${Date.now().toString().slice(-6)}-${rows.value.length}`,
      imageId: 2000 + rows.value.length,
      imageName: file.name,
      filePath: file.name,
      status: 'pending'
    });
  });
}

function addByPath(path: string) {
  const name = path.split('/').pop() || path;

  if (rows.value.some(row => row.filePath === path)) {
    window.$message?.warning('该路径已在批次中');
    return;
  }

  rows.value.push({
    taskId: `WEB-${Date.now().toString().slice(-6)}-${rows.value.length}`,
    imageId: 2000 + rows.value.length,
    imageName: name,
    filePath: path,
    status: 'pending'
  });
}

const pathInput = ref('');

function handleAddPath() {
  const value = pathInput.value.trim();

  if (!value) return;

  // support pasting multiple paths, one per line
  value.split('\n').forEach(line => {
    const item = line.trim();
    if (item) addByPath(item);
  });

  pathInput.value = '';
}

function removeRow(taskId: string) {
  rows.value = rows.value.filter(row => row.taskId !== taskId);
}

function clearRows() {
  stopPolling();
  rows.value = [];
}

function fillDemoBatch() {
  const samples = [
    'dataset/images/val/02a0f159d9da12590be8a3266406782f_658.jpg',
    'dataset/images/val/05f99526f9063bb5dbfc770aed5e0639_1.jpg',
    'dataset/images/test/17f146c6d742a6ba7f1aa5dc44883325_2.jpg',
    'dataset/images/test/2119807dccda806c717b1158a9dd3fc9_3.jpg',
    'dataset/images/test/2620f84a5f51aacf33c8a849f0ba1c5a_4.jpg'
  ];

  rows.value = samples.map((path, index) => ({
    taskId: `DEMO-${index + 1}`,
    imageId: 3000 + index,
    imageName: path.split('/').pop() || path,
    filePath: path,
    status: 'pending'
  }));
}

async function pollResults() {
  const pending = rows.value.filter(row => row.status === 'pending' || row.status === 'running');

  await Promise.all(
    pending.map(async row => {
      const { data, error } = await fetchDebugResult(row.taskId);

      if (error || !data) return;

      row.result = data;
      row.status = data.resultStatus === 'SUCCESS' ? 'success' : 'failed';
    })
  );

  if (!rows.value.some(row => row.status === 'pending' || row.status === 'running')) {
    stopPolling();
  }
}

function runDemoBatch() {
  usedDemo.value = true;

  rows.value.forEach((row, index) => {
    row.status = 'running';

    setTimeout(
      () => {
        // one task fails on purpose, mirroring the real partial-failure semantics
        if (index === rows.value.length - 1) {
          row.status = 'failed';
          row.result = {
            ...createMockImageResult(index + 1),
            taskId: row.taskId,
            resultStatus: 'FAILED',
            errorCode: 'IMAGE_NOT_FOUND',
            errorMsg: '图像文件不存在',
            targetCount: 0,
            targets: [],
            harvestStatus: null,
            imageWidth: null,
            imageHeight: null
          };
          return;
        }

        row.result = createMockImageResult(index + 11, { taskId: row.taskId, imageName: row.imageName });
        row.status = 'success';
      },
      500 + index * 350
    );
  });
}

async function handleSubmit() {
  if (!rows.value.length) {
    window.$message?.warning('请先添加图片');
    return;
  }

  submitting.value = true;
  usedDemo.value = false;

  rows.value.forEach(row => {
    row.status = 'pending';
    row.result = undefined;
  });

  const { error } = await fetchDetectBatch({
    traceId: `web-batch-${Date.now()}`,
    batchId: batchId.value,
    batchName: batchName.value || `批次 ${batchId.value}`,
    apiConfigId: apiConfigId.value,
    concurrency: concurrency.value,
    tasks: rows.value.map(row => ({
      taskId: row.taskId,
      filePath: row.filePath,
      imageId: row.imageId,
      imageName: row.imageName
    }))
  });

  submitting.value = false;

  if (error) {
    await serviceStore.check();

    if (serviceStore.isDemo) {
      window.$message?.warning('算法服务未启动，已切换为演示数据');
      runDemoBatch();
      return;
    }

    return;
  }

  window.$message?.success('批次已受理，正在处理');
  stopPolling();
  pollTimer = setInterval(pollResults, 1000);
}

onUnmounted(stopPolling);

// the header status tag reads this store; probe once on entry so it does not
// stay on "检测中" while the service is in fact reachable
onMounted(() => {
  serviceStore.check();
});
</script>

<template>
  <NSpace vertical :size="16">
    <NAlert v-if="serviceStore.isDemo" type="warning" :bordered="false" class="rd-8px">
      算法服务当前不可达，批次将以
      <strong>演示数据</strong>
      运行。启动服务后自动恢复真实推理。
    </NAlert>

    <NGrid :x-gap="16" :y-gap="16" responsive="screen" item-responsive>
      <NGi span="24 l:8">
        <NCard title="新建批次" :bordered="false" class="card-wrapper">
          <NForm label-placement="top" :show-feedback="false">
            <NFormItem label="批量添加图片（本地预览）">
              <NUpload
                multiple
                accept="image/*"
                :default-upload="false"
                :show-file-list="false"
                @change="handleUploadChange"
              >
                <NButton secondary block>
                  <template #icon>
                    <SvgIcon icon="mdi:image-multiple-outline" />
                  </template>
                  选择图片
                </NButton>
              </NUpload>
            </NFormItem>

            <NFormItem label="或粘贴算法服务可读取的路径（每行一个）" class="mt-12px">
              <NInput
                v-model:value="pathInput"
                type="textarea"
                :autosize="{ minRows: 3, maxRows: 6 }"
                placeholder="dataset/images/val/xxx.jpg"
              />
            </NFormItem>
            <div class="mt-8px flex gap-8px">
              <NButton size="small" secondary @click="handleAddPath">添加</NButton>
              <NButton size="small" quaternary @click="fillDemoBatch">填充示例批次</NButton>
            </div>

            <NGrid :cols="2" :x-gap="12" class="mt-16px">
              <NGi>
                <NFormItem label="batchId（唯一，重跑需更换）">
                  <NInputNumber v-model:value="batchId" :min="1" :show-button="false" class="w-full" />
                </NFormItem>
              </NGi>
              <NGi>
                <NFormItem label="apiConfigId">
                  <NInputNumber v-model:value="apiConfigId" :min="1" :show-button="false" class="w-full" />
                </NFormItem>
              </NGi>
            </NGrid>

            <NGrid :cols="2" :x-gap="12" class="mt-12px">
              <NGi>
                <NFormItem label="批次名称">
                  <NInput v-model:value="batchName" placeholder="如：A 棚早巡" clearable />
                </NFormItem>
              </NGi>
              <NGi>
                <NFormItem label="并发数">
                  <NInputNumber v-model:value="concurrency" :min="1" :max="8" class="w-full" />
                </NFormItem>
              </NGi>
            </NGrid>

            <NButton
              type="primary"
              block
              class="mt-20px"
              :loading="submitting"
              :disabled="!rows.length"
              @click="handleSubmit"
            >
              <template #icon>
                <SvgIcon icon="mdi:play-circle-outline" />
              </template>
              提交批次（{{ rows.length }} 张）
            </NButton>

            <NButton v-if="rows.length" quaternary block class="mt-8px" @click="clearRows">清空列表</NButton>
          </NForm>
        </NCard>
      </NGi>

      <NGi span="24 l:16">
        <NCard :bordered="false" class="card-wrapper">
          <template #header>
            <div class="flex-y-center gap-8px">
              <span>批次进度</span>
              <NTag v-if="usedDemo" size="small" type="warning" :bordered="false">演示数据</NTag>
              <NTag v-if="batchStatus === 'running'" size="small" type="info" :bordered="false">处理中</NTag>
              <NTag v-else-if="batchStatus === 'completed'" size="small" type="success" :bordered="false">
                全部成功
              </NTag>
              <NTag v-else-if="batchStatus === 'partial'" size="small" type="warning" :bordered="false">部分失败</NTag>
            </div>
          </template>

          <NEmpty v-if="!rows.length" description="添加图片后提交批次" class="py-80px" />

          <NSpace v-else vertical :size="16">
            <div>
              <div class="mb-8px flex-y-center justify-between text-13px">
                <span class="opacity-70">已完成 {{ stats.success + stats.failed }} / {{ stats.total }}</span>
                <span class="font-semibold tabular-nums">{{ progress }}%</span>
              </div>
              <NProgress :percentage="progress" :show-indicator="false" :height="10" />
            </div>

            <NGrid :cols="4" :x-gap="12" :y-gap="12" responsive="screen" item-responsive>
              <NGi span="2 s:1">
                <div class="rd-8px bg-[var(--layout-bg-color)] p-14px">
                  <div class="text-13px opacity-70">成功 / 失败</div>
                  <div class="mt-6px text-24px font-bold tabular-nums">
                    <span class="text-[#4d9b5e]">{{ stats.success }}</span>
                    <span class="mx-4px opacity-30">/</span>
                    <span class="text-[#d9303e]">{{ stats.failed }}</span>
                  </div>
                </div>
              </NGi>
              <NGi span="2 s:1">
                <div class="rd-8px bg-[var(--layout-bg-color)] p-14px">
                  <div class="text-13px opacity-70">成熟果累计</div>
                  <div class="mt-6px text-24px font-bold tabular-nums" :style="{ color: getTargetColor('RP') }">
                    {{ stats.ripe }}
                  </div>
                </div>
              </NGi>
              <NGi span="2 s:1">
                <div class="rd-8px bg-[var(--layout-bg-color)] p-14px">
                  <div class="text-13px opacity-70">未成熟果累计</div>
                  <div class="mt-6px text-24px font-bold tabular-nums" :style="{ color: getTargetColor('UR') }">
                    {{ stats.unripe }}
                  </div>
                </div>
              </NGi>
              <NGi span="2 s:1">
                <div class="rd-8px bg-[var(--layout-bg-color)] p-14px">
                  <div class="text-13px opacity-70">果梗累计</div>
                  <div class="mt-6px text-24px font-bold tabular-nums" :style="{ color: getTargetColor('PD') }">
                    {{ stats.stem }}
                  </div>
                </div>
              </NGi>
            </NGrid>

            <div class="max-h-420px overflow-auto">
              <div
                v-for="row in rows"
                :key="row.taskId"
                class="flex flex-wrap items-center justify-between gap-12px border-b border-b-[var(--layout-bg-color)] py-10px"
              >
                <div class="min-w-0 flex-1">
                  <div class="truncate text-14px font-medium">{{ row.imageName }}</div>
                  <div class="truncate text-12px opacity-50">{{ row.filePath }}</div>
                </div>

                <div v-if="row.status === 'success' && row.result" class="flex items-center gap-14px">
                  <TargetLegend code="RP" :count="row.result.ripeCount" :show-label="false" />
                  <TargetLegend code="UR" :count="row.result.unripeCount" :show-label="false" />
                  <TargetLegend code="PD" :count="row.result.stemCount" :show-label="false" />
                  <NTag
                    size="small"
                    :bordered="false"
                    :type="row.result.harvestStatus === '可采收' ? 'success' : 'default'"
                  >
                    {{ row.result.harvestStatus }}
                  </NTag>
                </div>

                <div v-else-if="row.status === 'failed' && row.result" class="text-13px text-[#d9303e]">
                  {{ ERROR_HINTS[row.result.errorCode || ''] || row.result.errorMsg }}
                </div>

                <div v-else-if="row.status === 'running'" class="flex-y-center gap-6px text-13px opacity-70">
                  <NSpin size="small" />
                  <span>推理中</span>
                </div>

                <div v-else class="text-13px opacity-40">待处理</div>

                <NButton v-if="row.status === 'pending'" quaternary circle size="small" @click="removeRow(row.taskId)">
                  <template #icon>
                    <SvgIcon icon="mdi:close" />
                  </template>
                </NButton>
              </div>
            </div>
          </NSpace>
        </NCard>
      </NGi>
    </NGrid>
  </NSpace>
</template>

<style scoped></style>
