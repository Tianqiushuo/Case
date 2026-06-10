<script setup lang="ts">
import { computed } from 'vue'
import { renderMarkdown } from '../utils/markdown'

const props = defineProps<{
  content?: string | null
  fallback?: string
}>()

const rawText = computed(() => (props.content || props.fallback || '').trim())

const segments = computed(() => {
  const text = rawText.value
  if (!text) return [] as string[]
  const parts = text
    .split(/\n{2,}|(?:\r?\n)(?=[-*#])|；(?=\S)|;(?=\S)/)
    .map((part) => part.trim())
    .filter(Boolean)
  if (parts.length > 1) return parts
  const sentences = text
    .split(/(?<=[。！？])\s*/)
    .map((part) => part.trim())
    .filter((part) => part.length > 24)
  return sentences.length > 2 ? sentences : []
})

const usePoints = computed(() => segments.value.length > 1)

const singleHtml = computed(() => (usePoints.value ? '' : renderMarkdown(rawText.value)))
</script>

<template>
  <ul v-if="usePoints" class="module-points">
    <li v-for="(segment, index) in segments" :key="index" v-html="renderMarkdown(segment)" />
  </ul>
  <div v-else-if="singleHtml" class="markdown-body detail-markdown" v-html="singleHtml" />
</template>
