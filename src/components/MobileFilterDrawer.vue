<script setup lang="ts">
import { ref, watch } from 'vue'
import { useBodyScrollLock } from '../composables/useBodyScrollLock'

const props = defineProps<{
  open: boolean
}>()

const emit = defineEmits<{
  close: []
  search: []
  reset: []
}>()

const scrollLocked = ref(false)
watch(
  () => props.open,
  (open) => {
    scrollLocked.value = open
  },
  { immediate: true },
)
useBodyScrollLock(scrollLocked)
</script>

<template>
  <Teleport to="body">
    <div
      class="mobile-filter-drawer-mask"
      :class="{ open }"
      aria-hidden="true"
      @click.self="emit('close')"
    >
      <aside
        class="mobile-filter-drawer"
        :class="{ open }"
        role="dialog"
        aria-modal="true"
        aria-label="筛选条件"
        @click.stop
      >
        <header class="mobile-filter-drawer-head">
          <h2>筛选条件</h2>
          <button class="close" type="button" aria-label="关闭筛选" @click="emit('close')">×</button>
        </header>
        <div class="mobile-filter-drawer-body">
          <slot />
        </div>
        <footer class="mobile-filter-drawer-actions">
          <button class="plain-button" type="button" @click="emit('reset')">重置</button>
          <button class="primary-button" type="button" @click="emit('search')">搜索</button>
        </footer>
      </aside>
    </div>
  </Teleport>
</template>
