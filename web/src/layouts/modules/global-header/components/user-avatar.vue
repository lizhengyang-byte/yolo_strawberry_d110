<script setup lang="ts">
import { computed } from 'vue';
import { useServiceStore } from '@/store/modules/service';
import { useRouterPush } from '@/hooks/common/router';

defineOptions({
  name: 'UserAvatar'
});

/**
 * The algo service has no login, so the header slot shows the live service
 * status instead of a user avatar; clicking it opens the settings page.
 */
const serviceStore = useServiceStore();
const { routerPushByKey } = useRouterPush();

const statusMeta = computed(() => {
  if (serviceStore.status === 'online') {
    return { type: 'success' as const, text: '服务在线', icon: 'mdi:check-circle-outline' };
  }

  if (serviceStore.status === 'offline') {
    return { type: 'warning' as const, text: '演示模式', icon: 'mdi:cloud-off-outline' };
  }

  return { type: 'default' as const, text: '检测中', icon: 'mdi:loading' };
});
</script>

<template>
  <NButton quaternary @click="routerPushByKey('settings')">
    <NTag :type="statusMeta.type" :bordered="false" round size="small">
      <template #icon>
        <SvgIcon :icon="statusMeta.icon" />
      </template>
      {{ statusMeta.text }}
    </NTag>
  </NButton>
</template>

<style scoped></style>
