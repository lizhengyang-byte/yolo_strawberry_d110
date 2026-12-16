import { computed, ref } from 'vue';
import { defineStore } from 'pinia';
import { fetchHealth } from '@/service/api';
import { SetupStoreId } from '@/enum';

/**
 * Tracks whether the algo service is reachable.
 *
 * The pages fall back to demo data when it is offline, so the UI stays
 * explorable without the python service running.
 */
export const useServiceStore = defineStore(SetupStoreId.Service, () => {
  const status = ref<'unknown' | 'online' | 'offline'>('unknown');
  const modelVersion = ref('');
  const device = ref<string | null>(null);
  const lastCheckedAt = ref<string>('');
  const checking = ref(false);
  const lastError = ref('');

  const isOnline = computed(() => status.value === 'online');

  /** whether the UI should present mock data */
  const isDemo = computed(() => status.value === 'offline');

  async function check() {
    checking.value = true;

    const { data, error } = await fetchHealth();

    if (!error && data) {
      status.value = 'online';
      modelVersion.value = data.modelVersion || '';
      device.value = data.device ?? null;
      lastError.value = '';
    } else {
      status.value = 'offline';
      lastError.value = error?.message || '算法服务不可达';
    }

    lastCheckedAt.value = new Date().toLocaleTimeString('zh-CN', { hour12: false });
    checking.value = false;

    return status.value === 'online';
  }

  return {
    status,
    modelVersion,
    device,
    lastCheckedAt,
    checking,
    lastError,
    isOnline,
    isDemo,
    check
  };
});
