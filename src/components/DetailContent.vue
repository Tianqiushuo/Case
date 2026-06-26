<script setup lang="ts">
import { computed } from 'vue'
import { renderMarkdown } from '../utils/markdown'

const props = defineProps<{
  content?: string | null
}>()

const html = computed(() => {
  const raw = props.content ?? ''
  if (!raw.trim()) return ''
  return renderMarkdown(raw)
})
</script>

<template>
  <div v-if="html" class="markdown-body detail-markdown" v-html="html" />
</template>
