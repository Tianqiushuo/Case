<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useBodyScrollLock } from '../composables/useBodyScrollLock'
import { useSharedBreakpoint } from '../composables/useBreakpoint'
import { useFilterMenu } from '../composables/useFilterMenu'
import type { FilterGroup, TreeNode } from '../types/case'
import FilterMenuContent from './FilterMenuContent.vue'

const props = defineProps<{
  label: string
  triggerLabel: string
  menuId: string
  group?: FilterGroup
  treeData?: TreeNode[]
  areaData?: Record<string, string[]>
  options?: string[]
  selected: Record<FilterGroup, Set<string>>
}>()

const emit = defineEmits<{
  toggle: [group: FilterGroup, value: string, checked: boolean]
}>()

const { isMobile } = useSharedBreakpoint()
const { isOpen, toggle, close } = useFilterMenu(props.menuId)
const collapsedNodes = ref(new Set<string>())
const triggerRef = ref<HTMLInputElement | null>(null)
const panelStyle = ref<Record<string, string>>({})

const sheetOpen = computed(() => isOpen.value && isMobile.value)
const isOptionMenu = computed(() => Boolean(props.options?.length))
const useCascader = computed(
  () =>
    Boolean(props.areaData) ||
    (Boolean(props.treeData) && (props.group === 'industry' || props.group === 'product')),
)
const menuSearchText = ref('')

useBodyScrollLock(sheetOpen)

function toggleNode(key: string) {
  if (collapsedNodes.value.has(key)) collapsedNodes.value.delete(key)
  else collapsedNodes.value.add(key)
}

function initCollapsed(nodes: Array<TreeNode | string>, prefix = '') {
  nodes.forEach((node, index) => {
    if (typeof node !== 'string') {
      const key = `${prefix}${node.label}-${index}`
      collapsedNodes.value.add(key)
      initCollapsed(node.children, `${key}/`)
    }
  })
}

function updatePanelPosition() {
  if (!triggerRef.value || isMobile.value) return
  const rect = triggerRef.value.getBoundingClientRect()
  const panelWidth = useCascader.value ? 520 : Math.max(rect.width, 280)
  const viewportPadding = 12
  let left = rect.left
  if (left + panelWidth > window.innerWidth - viewportPadding) {
    left = Math.max(viewportPadding, window.innerWidth - panelWidth - viewportPadding)
  }

  panelStyle.value = {
    top: `${rect.bottom + 6}px`,
    left: `${left}px`,
    width: `${panelWidth}px`,
  }
}

function onDocumentClick(event: MouseEvent) {
  if (isMobile.value) return
  if (!(event.target as HTMLElement).closest(`[data-menu-id="${props.menuId}"]`)) {
    close()
  }
}

function onWindowChange() {
  if (isOpen.value) updatePanelPosition()
}

watch(isOpen, async (open) => {
  if (!open) {
    menuSearchText.value = ''
    return
  }
  await nextTick()
  updatePanelPosition()
})

watch(isMobile, (mobile) => {
  if (mobile) close()
})

onMounted(() => {
  if (props.treeData) initCollapsed(props.treeData)
  if (props.areaData) {
    Object.keys(props.areaData).forEach((province) => collapsedNodes.value.add(`area-${province}`))
  }
  document.addEventListener('click', onDocumentClick)
  window.addEventListener('resize', onWindowChange)
  window.addEventListener('scroll', onWindowChange, true)
})

onUnmounted(() => {
  document.removeEventListener('click', onDocumentClick)
  window.removeEventListener('resize', onWindowChange)
  window.removeEventListener('scroll', onWindowChange, true)
})
</script>

<template>
  <div class="field tree-field" :data-menu-id="menuId">
    <label>{{ label }}</label>
    <div class="multi-trigger-wrap" :class="{ 'multi-trigger-wrap--open': isOpen }">
      <input
        ref="triggerRef"
        class="multi-trigger multi-trigger-input"
        :class="{ 'multi-trigger--open': isOpen }"
        type="search"
        :value="isOpen ? menuSearchText : ''"
        :placeholder="triggerLabel"
        :aria-label="`${label}筛选`"
        @focus="() => { if (!isOpen) toggle() }"
        @click.stop="() => { if (!isOpen) toggle() }"
        @input="menuSearchText = ($event.target as HTMLInputElement).value"
      />
      <button
        class="multi-trigger-toggle"
        type="button"
        :aria-label="isOpen ? '收起' : '展开'"
        @click.stop="toggle"
      />
    </div>

    <div
      v-if="!isMobile && !useCascader"
      class="tree-menu"
      :class="{ open: isOpen, 'option-menu': isOptionMenu }"
    >
      <FilterMenuContent
        :options="options"
        :area-data="areaData"
        :tree-data="treeData"
        :group="group"
        :selected="selected"
        :collapsed-nodes="collapsedNodes"
        :search-text="menuSearchText"
        @update:search-text="menuSearchText = $event"
        @toggle="(g, v, c) => emit('toggle', g, v, c)"
        @toggle-node="toggleNode"
      />
    </div>

    <Teleport to="body">
      <div
        v-if="!isMobile && useCascader && isOpen"
        class="cascader-dropdown"
        :data-menu-id="menuId"
        :style="panelStyle"
      >
        <FilterMenuContent
          :options="options"
          :area-data="areaData"
          :tree-data="treeData"
          :group="group"
          :selected="selected"
          :collapsed-nodes="collapsedNodes"
          :search-text="menuSearchText"
          @update:search-text="menuSearchText = $event"
          @toggle="(g, v, c) => emit('toggle', g, v, c)"
          @toggle-node="toggleNode"
        />
      </div>

      <div v-if="isMobile && isOpen" class="filter-sheet-mask" @click.self="close">
        <div class="filter-sheet" role="dialog" :aria-label="label">
          <div class="filter-sheet-head">
            <strong>{{ label }}</strong>
            <button class="filter-sheet-done" type="button" @click="close">完成</button>
          </div>
          <div class="filter-sheet-body">
            <FilterMenuContent
              :options="options"
              :area-data="areaData"
              :tree-data="treeData"
              :group="group"
              :selected="selected"
              :collapsed-nodes="collapsedNodes"
              :search-text="menuSearchText"
              @update:search-text="menuSearchText = $event"
              @toggle="(g, v, c) => emit('toggle', g, v, c)"
              @toggle-node="toggleNode"
            />
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>
