<script setup lang="ts">
import { computed } from 'vue'
import { renderMarkdown } from '../utils/markdown'

const props = defineProps<{
  content?: string | null
  fallback?: string
}>()

const html = computed(() => renderMarkdown(props.content || props.fallback || ''))
</script>

<template>
  <div v-if="html" class="markdown-body" v-html="html" />
</template>
