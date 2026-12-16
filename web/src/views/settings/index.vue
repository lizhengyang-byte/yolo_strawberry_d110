<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { fetchDebugCallbacks } from '@/service/api';
import { useServiceStore } from '@/store/modules/service';
import { localStg } from '@/utils/storage';

defineOptions({
  name: 'SettingsPage'
});

const serviceStore = useServiceStore();

const apiKey = ref(localStg.get('apiKey') || '');
const callbacks = ref<Api.Strawberry.CallbackRecord[]>([]);
const loadingCallbacks = ref(false);
const callbackLimit = ref(50);

/** inference params are passed to the service through `apiConfigId` overrides */
const inference = ref({
  conf: 0.25,
  iou: 0.45,
  imgsz: 640,
  maxDet: 300
});

const statusMeta = computed(() => {
  if (serviceStore.status === 'online') {
    return { type: 'success' as const, text: '在线', icon: 'mdi:check-circle-outline' };
  }
  if (serviceStore.status === 'offline') {
    return { type: 'error' as const, text: '离线', icon: 'mdi:cloud-off-outline' };
  }

  return { type: 'default' as const, text: '未检测', icon: 'mdi:help-circle-outline' };
});

async function loadCallbacks() {
  loadingCallbacks.value = true;

  const { data, error } = await fetchDebugCallbacks(callbackLimit.value);

  loadingCallbacks.value = false;

  if (!error && data) {
    callbacks.value = data.items || [];
  }
}

function saveApiKey() {
  localStg.set('apiKey', apiKey.value.trim());
  window.$message?.success('已保存，重新发起请求后生效');
}

function clearApiKey() {
  apiKey.value = '';
  localStg.remove('apiKey');
  window.$message?.info('已清除 API Key');
}

function copyConfigs() {
  const payload = JSON.stringify(
    {
      '1': {
        conf: inference.value.conf,
        iou: inference.value.iou,
        imgsz: inference.value.imgsz,
        maxDet: inference.value.maxDet
      }
    },
    null,
    2
  );

  navigator.clipboard?.writeText(payload);
  window.$message?.success('已复制，写入 webtask/configs.json 即可生效');
}

onMounted(() => {
  serviceStore.check();
  loadCallbacks();
});
</script>

<template>
  <NSpace vertical :size="16">
    <NGrid :x-gap="16" :y-gap="16" responsive="screen" item-responsive>
      <NGi span="24 l:12">
        <NCard title="模型与服务状态" :bordered="false" class="card-wrapper">
          <template #header-extra>
            <NButton size="small" secondary :loading="serviceStore.checking" @click="serviceStore.check()">
              <template #icon>
                <SvgIcon icon="mdi:refresh" />
              </template>
              重新检测
            </NButton>
          </template>

          <NDescriptions :column="1" label-placement="left" bordered>
            <NDescriptionsItem label="连接状态">
              <NTag :type="statusMeta.type" :bordered="false" round>
                <template #icon>
                  <SvgIcon :icon="statusMeta.icon" />
                </template>
                {{ statusMeta.text }}
              </NTag>
            </NDescriptionsItem>
            <NDescriptionsItem label="模型版本">{{ serviceStore.modelVersion || '—' }}</NDescriptionsItem>
            <NDescriptionsItem label="推理设备">{{ serviceStore.device || '—' }}</NDescriptionsItem>
            <NDescriptionsItem label="最近检测">{{ serviceStore.lastCheckedAt || '—' }}</NDescriptionsItem>
            <NDescriptionsItem v-if="serviceStore.lastError" label="错误信息">
              <span class="text-[#d9303e]">{{ serviceStore.lastError }}</span>
            </NDescriptionsItem>
          </NDescriptions>

          <NAlert type="info" :bordered="false" class="mt-16px rd-8px">
            后端固定加载单个模型实例，<code>modelVersion</code> 始终回传实际加载的权重版本；
            <code>apiConfigId</code> 仅可覆盖推理参数，不支持切换权重文件。
          </NAlert>
        </NCard>
      </NGi>

      <NGi span="24 l:12">
        <NCard title="推理参数（apiConfigId 覆盖）" :bordered="false" class="card-wrapper">
          <NForm label-placement="left" label-width="120" :show-feedback="false">
            <NFormItem label="置信度 conf">
              <NSlider v-model:value="inference.conf" :min="0" :max="1" :step="0.01" class="w-full" />
              <span class="ml-12px w-44px text-right tabular-nums">{{ inference.conf.toFixed(2) }}</span>
            </NFormItem>
            <NFormItem label="NMS IoU">
              <NSlider v-model:value="inference.iou" :min="0" :max="1" :step="0.01" class="w-full" />
              <span class="ml-12px w-44px text-right tabular-nums">{{ inference.iou.toFixed(2) }}</span>
            </NFormItem>
            <NFormItem label="推理尺寸 imgsz">
              <NInputNumber v-model:value="inference.imgsz" :min="32" :max="1280" :step="32" class="w-full" />
            </NFormItem>
            <NFormItem label="最大检测数 maxDet">
              <NInputNumber v-model:value="inference.maxDet" :min="1" :max="1000" :step="10" class="w-full" />
            </NFormItem>
          </NForm>

          <NButton type="primary" secondary block class="mt-16px" @click="copyConfigs">
            <template #icon>
              <SvgIcon icon="mdi:content-copy" />
            </template>
            复制为 configs.json
          </NButton>
          <div class="mt-8px text-12px opacity-60">
            这些参数由算法服务侧的 <code>webtask/configs.json</code> 读取，保存后需重启服务。
          </div>
        </NCard>
      </NGi>
    </NGrid>

    <NGrid :x-gap="16" :y-gap="16" responsive="screen" item-responsive>
      <NGi span="24 l:12">
        <NCard title="访问鉴权" :bordered="false" class="card-wrapper">
          <NForm label-placement="top" :show-feedback="false">
            <NFormItem label="API Key（算法服务设置 API_KEY 时必填）">
              <NInput v-model:value="apiKey" type="password" show-password-on="click" placeholder="留空表示不携带鉴权头" />
            </NFormItem>
            <NSpace class="mt-12px">
              <NButton type="primary" @click="saveApiKey">保存</NButton>
              <NButton quaternary @click="clearApiKey">清除</NButton>
            </NSpace>
          </NForm>
          <div class="mt-12px text-12px opacity-60">
            保存后请求会携带 <code>Authorization: Bearer &lt;API_KEY&gt;</code>，仅存于本机浏览器。
          </div>
        </NCard>
      </NGi>

      <NGi span="24 l:12">
        <NCard :bordered="false" class="card-wrapper">
          <template #header>回调记录</template>
          <template #header-extra>
            <NButton size="small" quaternary :loading="loadingCallbacks" @click="loadCallbacks">
              <template #icon>
                <SvgIcon icon="mdi:refresh" />
              </template>
              刷新
            </NButton>
          </template>

          <NEmpty v-if="!callbacks.length" description="暂无回调记录" class="py-40px" />
          <div v-else class="max-h-300px overflow-auto">
            <div
              v-for="(item, index) in callbacks"
              :key="index"
              class="flex-y-center justify-between gap-12px border-b border-b-[var(--layout-bg-color)] py-8px text-13px"
            >
              <div class="min-w-0 flex-1">
                <div class="truncate font-medium">
                  {{ item.payload.results?.[0]?.taskId || '—' }}
                </div>
                <div class="truncate text-12px opacity-50">
                  {{ item.payload.results?.[0]?.resultStatus }} · {{ item.at }}
                </div>
              </div>
              <NTag
                size="small"
                :bordered="false"
                :type="item.status === 'sent' ? 'success' : item.status === 'failed' ? 'error' : 'default'"
              >
                {{ item.status === 'sent' ? '已发送' : item.status === 'failed' ? '失败' : '本地留存' }}
              </NTag>
            </div>
          </div>
          <div class="mt-8px text-12px opacity-60">
            未配置 <code>PLATFORM_CALLBACK_URL</code> 时回调只存内存，状态显示为“本地留存”。
          </div>
        </NCard>
      </NGi>
    </NGrid>
  </NSpace>
</template>

<style scoped></style>
