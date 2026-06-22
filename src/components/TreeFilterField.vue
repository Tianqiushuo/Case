<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useBodyScrollLock } from '../composables/useBodyScrollLock'
import { useSharedBreakpoint } from '../composables/useBreakpoint'
import { useFilterMenu } from '../composables/useFilterMenu'
import type { FilterGroup, TreeNode } from '../types/case'
import { FILTER_DEFAULTS } from '../utils/caseUtils'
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
  clear: []
}>()

const { isMobile } = useSharedBreakpoint()
const { isOpen, toggle, close } = useFilterMenu(props.menuId)
const collapsedNodes = ref(new Set<string>())
const triggerWrapRef = ref<HTMLElement | null>(null)
const anchorFlipRight = ref(false)

const sheetOpen = computed(() => isOpen.value && isMobile.value)
const isOptionMenu = computed(() => Boolean(props.options?.length))
const useCascader = computed(
  () =>
    Boolean(props.areaData) ||
    (Boolean(props.treeData) && (props.group === 'industry' || props.group === 'product')),
)
const menuSearchText = ref('')

const placeholderDefault = computed(() => {
  switch (props.menuId) {
    case 'area':
      return FILTER_DEFAULTS.area
    case 'industry':
      return FILTER_DEFAULTS.industry
    case 'product':
      return FILTER_DEFAULTS.product
    default:
      return props.triggerLabel
  }
})

const hasSelection = computed(() => props.triggerLabel !== placeholderDefault.value)

const inputDisplayValue = computed(() => {
  if (isOpen.value) return menuSearchText.value
  if (hasSelection.value) return props.triggerLabel
  return ''
})

const inputPlaceholder = computed(() => {
  if (isOpen.value) return `搜索${props.label}`
  return placeholderDefault.value
})

function onClearSelection() {
  menuSearchText.value = ''
  emit('clear')
  close()
}

function onNativeSearch(event: Event) {
  const el = event.target as HTMLInputElement
  if (!el.value.trim()) {
    if (hasSelection.value) {
      onClearSelection()
      return
    }
    if (isOpen.value) menuSearchText.value = ''
  }
}

function onTriggerActivate(event: Event) {
  if ((event.target as HTMLElement).closest('.multi-trigger-clear')) return
  if (!isOpen.value) toggle()
}

function onTriggerKeydown(event: KeyboardEvent) {
  if (isOpen.value) return
  const allowed = new Set(['Tab', 'Enter', 'Escape', 'Shift', 'Control', 'Alt', 'Meta'])
  if (allowed.has(event.key)) return
  event.preventDefault()
}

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
  if (!triggerWrapRef.value || isMobile.value) return
  const rect = triggerWrapRef.value.getBoundingClientRect()
  const panelWidth = Math.min(useCascader.value ? 520 : Math.max(rect.width, 280), window.innerWidth - 24)
  const viewportPadding = 12
  anchorFlipRight.value = rect.left + panelWidth > window.innerWidth - viewportPadding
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
  <div class="field tree-field" :class="{ 'tree-field--open': isOpen }" :data-menu-id="menuId">
    <label>{{ label }}</label>
    <div
      ref="triggerWrapRef"
      class="multi-trigger-wrap"
      :class="{
        'multi-trigger-wrap--open': isOpen,
        'multi-trigger-wrap--has-value': hasSelection && !isOpen,
      }"
    >
      <input
        class="multi-trigger multi-trigger-input"
        :class="{ 'multi-trigger--open': isOpen }"
        :type="isOpen ? 'search' : 'text'"
        :value="inputDisplayValue"
        :placeholder="inputPlaceholder"
        :readonly="!isOpen && hasSelection"
        :aria-label="`${label}筛选`"
        @focus="onTriggerActivate"
        @click.stop="onTriggerActivate"
        @input="menuSearchText = ($event.target as HTMLInputElement).value"
        @search="onNativeSearch"
        @keydown="onTriggerKeydown"
      />
      <button
        v-if="hasSelection && !isOpen"
        class="multi-trigger-clear"
        type="button"
        aria-label="清除已选"
        @mousedown.prevent
        @click.stop.prevent="onClearSelection"
      >
        ×
      </button>
      <button
        class="multi-trigger-toggle"
        type="button"
        :aria-label="isOpen ? '收起' : '展开'"
        @click.stop="toggle"
      />
      <div
        v-if="!isMobile && useCascader && isOpen"
        class="cascader-dropdown"
        :class="{ 'cascader-dropdown--flip': anchorFlipRight }"
        :data-menu-id="menuId"
      >
        <FilterMenuContent
          :options="options"
          :area-data="areaData"
          :tree-data="treeData"
          :group="group"
          :selected="selected"
          :collapsed-nodes="collapsedNodes"
          :search-text="menuSearchText"
          hide-search-input
          @update:search-text="menuSearchText = $event"
          @toggle="(g, v, c) => emit('toggle', g, v, c)"
          @toggle-node="toggleNode"
        />
        <div class="cascader-dropdown-footer">
          <button class="primary-button cascader-confirm-btn" type="button" @click.stop="close">确认</button>
        </div>
      </div>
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
