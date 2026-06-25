<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { FilterGroup, TreeNode } from '../types/case'
import {
  areaToParentChildMap,
  hierarchyChildKey,
  isParentFullySelected,
  isPrimaryHierarchyChecked,
  matchesFilterSearch,
  treeToParentChildMap,
} from '../utils/filterSelection'
import TreeNodeItem from './TreeNodeItem.vue'

const props = defineProps<{
  group?: FilterGroup
  treeData?: TreeNode[]
  areaData?: Record<string, string[]>
  options?: string[]
  selected: Record<FilterGroup, Set<string>>
  collapsedNodes: Set<string>
  searchText?: string
  hideSearchInput?: boolean
}>()

const emit = defineEmits<{
  toggle: [group: FilterGroup, value: string, checked: boolean]
  toggleNode: [key: string]
  'update:searchText': [value: string]
}>()

const useCascader = computed(
  () =>
    Boolean(props.areaData) ||
    (Boolean(props.treeData) && (props.group === 'industry' || props.group === 'product')),
)

const activePrimary = ref('')

const areaEntries = computed(() =>
  props.areaData ? Object.entries(props.areaData).map(([label, children]) => ({ label, children })) : [],
)

const treeEntries = computed(() =>
  props.treeData
    ? props.treeData.map((node) => ({
        label: node.label,
        children: node.children.map((child) => (typeof child === 'string' ? child : child.label)),
      }))
    : [],
)

const searchQuery = computed({
  get: () => props.searchText ?? '',
  set: (value: string) => emit('update:searchText', value),
})

const childMap = computed(() => {
  if (props.areaData) return areaToParentChildMap(props.areaData)
  if (props.treeData) return treeToParentChildMap(props.treeData)
  return new Map<string, string[]>()
})

const primaryItems = computed(() => {
  const items = props.areaData ? areaEntries.value : treeEntries.value
  const q = searchQuery.value
  if (!q.trim()) return items
  return items.filter((item) => {
    if (matchesFilterSearch(item.label, q)) return true
    return item.children.some((child) => matchesFilterSearch(child, q))
  })
})

const activePrimaryItem = computed(() =>
  primaryItems.value.find((item) => item.label === activePrimary.value),
)

const activeChildren = computed(() => {
  const children = activePrimaryItem.value?.children ?? []
  const q = searchQuery.value.trim()
  if (!q) return children
  // 搜索命中省/大类名称时，展示其全部下级（如搜「安徽」应列出下属市）
  if (activePrimaryItem.value && matchesFilterSearch(activePrimaryItem.value.label, q)) {
    return children
  }
  return children.filter((child) => matchesFilterSearch(child, q))
})

const filteredOptions = computed(() => {
  if (!props.options) return []
  const q = searchQuery.value
  if (!q.trim()) return props.options
  return props.options.filter((option) => matchesFilterSearch(option, q))
})

const activeHasChildren = computed(() => (activePrimaryItem.value?.children?.length ?? 0) > 0)

watch(
  primaryItems,
  (items) => {
    if (!items.length) {
      activePrimary.value = ''
      return
    }
    const q = searchQuery.value.trim()
    const exactParent = q ? items.find((item) => item.label === q || matchesFilterSearch(item.label, q)) : null
    if (exactParent && items.some((item) => item.label === exactParent.label)) {
      activePrimary.value = exactParent.label
      return
    }
    if (!items.some((item) => item.label === activePrimary.value)) {
      activePrimary.value = items[0].label
    }
  },
  { immediate: true },
)

const selectionToken = computed(() => {
  const group = props.group
  if (!group) return ''
  const set = props.selected[group]
  return set ? [...set].sort().join('\u0001') : ''
})

function selectedSet(group: FilterGroup) {
  return props.selected[group] ?? new Set<string>()
}

function isChecked(group: FilterGroup, value: string) {
  return selectedSet(group).has(value)
}

function isPrimaryChecked(label: string) {
  const group = primaryGroup()
  if (props.areaData) {
    const provinces = selectedSet('provinces')
    const cities = selectedSet('cities')
    const merged = new Set<string>([...provinces, ...cities])
    return isParentFullySelected(label, childMap.value, merged)
  }
  return isPrimaryHierarchyChecked(label, childMap.value, selectedSet(group))
}

function onPrimaryToggle(label: string, event: Event) {
  onToggle(primaryGroup(), label, event)
}

function onToggle(group: FilterGroup, value: string, event: Event) {
  emit('toggle', group, value, (event.target as HTMLInputElement).checked)
}

function selectPrimary(label: string) {
  activePrimary.value = label
}

function isChildChecked(child: string) {
  if (props.areaData) return isChecked('cities', child)
  const parent = activePrimary.value
  const group = props.group!
  return isChecked(group, hierarchyChildKey(parent, child)) || isChecked(group, parent)
}

function primaryGroup(): FilterGroup {
  return props.areaData ? 'provinces' : props.group!
}

function onChildToggle(child: string, event: Event) {
  if (props.areaData) {
    onToggle('cities', child, event)
    return
  }
  onToggle(props.group!, hierarchyChildKey(activePrimary.value, child), event)
}
</script>

<template>
  <div v-if="!hideSearchInput && (options || useCascader || treeData)" class="filter-menu-search">
    <input
      class="filter-menu-search-input"
      type="search"
      :value="searchQuery"
      placeholder="输入关键词筛选"
      aria-label="筛选项搜索"
      @input="searchQuery = ($event.target as HTMLInputElement).value"
    />
  </div>

  <ul v-if="options" class="option-list">
    <li v-if="!filteredOptions.length" class="filter-menu-empty">无匹配项</li>
    <li v-for="option in filteredOptions" :key="option">
      <label class="cascader-item">
        <input
          type="checkbox"
          :checked="isChecked(group!, option)"
          @change="onToggle(group!, option, $event)"
        />
        <span>{{ option }}</span>
      </label>
    </li>
  </ul>

  <div v-else-if="useCascader" class="cascader-menu">
    <div class="cascader-col cascader-col--primary">
      <ul>
        <li v-if="!primaryItems.length" class="filter-menu-empty">无匹配项</li>
        <li
          v-for="item in primaryItems"
          :key="`${item.label}-${selectionToken}`"
          class="cascader-row"
          :class="{ active: activePrimary === item.label }"
        >
          <div class="cascader-item" @mouseenter="selectPrimary(item.label)" @click="selectPrimary(item.label)">
            <label class="cascader-check" @click.stop>
              <input
                type="checkbox"
                :checked="isPrimaryChecked(item.label)"
                @change="onPrimaryToggle(item.label, $event)"
              />
            </label>
            <span class="cascader-label">{{ item.label }}</span>
            <span v-if="item.children.length" class="cascader-arrow" aria-hidden="true">›</span>
          </div>
        </li>
      </ul>
    </div>

    <div class="cascader-col cascader-col--secondary">
      <ul v-if="activeHasChildren">
        <li v-if="!activeChildren.length" class="filter-menu-empty">无匹配项</li>
        <li v-for="child in activeChildren" :key="`${activePrimary}-${child}-${selectionToken}`">
          <label class="cascader-item cascader-item--child">
            <input
              type="checkbox"
              :checked="isChildChecked(child)"
              @change="onChildToggle(child, $event)"
            />
            <span class="cascader-label">{{ child }}</span>
          </label>
        </li>
      </ul>
      <p v-else class="cascader-empty">暂无下级选项</p>
    </div>
  </div>

  <ul v-else-if="treeData" class="tree-list">
    <TreeNodeItem
      v-for="(node, index) in treeData"
      :key="`${node.label}-${index}`"
      :node="node"
      :group="group!"
      :node-key="`${node.label}-${index}`"
      :collapsed-nodes="collapsedNodes"
      :selected="selected"
      :root="true"
      @toggle="(g, v, c) => emit('toggle', g, v, c)"
      @toggle-node="(k) => emit('toggleNode', k)"
    />
  </ul>
</template>
