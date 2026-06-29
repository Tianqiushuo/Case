<script setup lang="ts">
import type { ImShareClient } from '../utils/imShare'

defineProps<{
  open: boolean
}>()

const emit = defineEmits<{
  close: []
  pick: [client: ImShareClient]
}>()
</script>

<template>
  <div v-if="open" class="im-share-mask" @click.self="emit('close')">
    <div class="im-share-sheet" role="dialog" aria-modal="true" aria-labelledby="imShareTitle">
      <h3 id="imShareTitle">选择分享方式</h3>
      <p>将案例 PDF 发送至联系人</p>
      <div class="im-share-actions">
        <button class="im-share-option" type="button" @click="emit('pick', 'wecom')">
          <i class="fa-brands fa-weixin" aria-hidden="true" />
          企业微信
        </button>
        <button class="im-share-option" type="button" @click="emit('pick', 'wechat')">
          <i class="fa-brands fa-weixin" aria-hidden="true" />
          微信
        </button>
      </div>
      <button class="im-share-cancel" type="button" @click="emit('close')">取消</button>
    </div>
  </div>
</template>
