<script setup lang="ts">
import { computed } from 'vue'
import { normalizeCaseMarkdown } from '../utils/caseContent'
import { enrichReadableMarkdown } from '../utils/readableMarkdown'
import { renderMarkdown } from '../utils/markdown'

const props = defineProps<{
  content?: string | null
  fallback?: string
  companyName?: string
  /** 客户需求 / 方案介绍 / 方案效果：启用图标分点排版 */
  enrich?: 'requirements' | 'solution' | 'effect'
}>()

const html = computed(() => {
  const raw = (props.content || props.fallback || '').trim()
  if (!raw) return ''
  if (props.enrich) {
    return renderMarkdown(enrichReadableMarkdown(raw, props.enrich, props.companyName))
  }
  return renderMarkdown(normalizeCaseMarkdown(raw, props.companyName))
})
</script>

<template>
  <div v-if="html" class="markdown-body detail-markdown" v-html="html" />
</template>
