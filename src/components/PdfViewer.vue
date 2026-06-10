<script setup lang="ts">
defineProps<{
  open: boolean
  title: string
  pdfUrl: string
  externalPdfUrl?: string
  sourceHint?: string
}>()

const emit = defineEmits<{
  close: []
}>()
</script>

<template>
  <div class="preview-mask" :class="{ open }" :aria-hidden="!open" @click.self="emit('close')">
    <article class="preview-page pdf-viewer-page" role="dialog" aria-modal="true">
      <div class="preview-toolbar">
        <div class="pdf-toolbar-main">
          <strong>{{ title }}</strong>
          <p v-if="sourceHint" class="pdf-source-hint">{{ sourceHint }}</p>
        </div>
        <div class="preview-actions">
          <a
            v-if="externalPdfUrl || pdfUrl"
            class="plain-button"
            :href="externalPdfUrl || pdfUrl"
            target="_blank"
            rel="noopener noreferrer"
          >新窗口打开</a>
          <button class="plain-button" type="button" @click="emit('close')">关闭</button>
        </div>
      </div>
      <div class="preview-content pdf-viewer-content">
        <iframe v-if="open && pdfUrl" class="pdf-frame" :src="pdfUrl" :title="title" />
      </div>
    </article>
  </div>
</template>

<style scoped>
.pdf-viewer-page {
  width: min(1200px, 100%);
  height: min(92vh, 980px);
  display: flex;
  flex-direction: column;
}

.pdf-toolbar-main {
  min-width: 0;
}

.pdf-source-hint {
  margin: 4px 0 0;
  color: #697d93;
  font-size: 13px;
}

.preview-actions .plain-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  text-decoration: none;
  cursor: pointer;
}

.pdf-viewer-content {
  flex: 1;
  min-height: 0;
  padding: 0;
}

.pdf-frame {
  width: 100%;
  height: 100%;
  min-height: 70vh;
  border: 0;
  background: #fff;
}
</style>
