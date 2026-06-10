<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { FilterGroup, TreeNode } from '../types/case'
import TreeNodeItem from './TreeNodeItem.vue'

const props = defineProps<{
  group?: FilterGroup
  treeData?: TreeNode[]
  areaData?: Record<string, string[]>
  options?: string[]
  selected: Record<FilterGroup, Set<string>>
  collapsedNodes: Set<string>
}>()

const emit = defineEmits<{
  toggle: [group: FilterGroup, value: string, checked: boolean]
  toggleNode: [key: string]
}>()

const useCascader = computed(() => Boolean(props.areaData) || (Boolean(props.treeData) && props.group === 'industry'))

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

const primaryItems = computed(() => (props.areaData ? areaEntries.value : treeEntries.value))

const activeChildren = computed(() => {
  const current = primaryItems.value.find((item) => item.label === activePrimary.value)
  return current?.children ?? []
})

const activeHasChildren = computed(() => activeChildren.value.length > 0)

watch(
  primaryItems,
  (items) => {
    if (!items.length) {
      activePrimary.value = ''
      return
    }
    if (!items.some((item) => item.label === activePrimary.value)) {
      activePrimary.value = items[0].label
    }
  },
  { immediate: true },
)

function isChecked(group: FilterGroup, value: string) {
  return props.selected[group]?.has(value) ?? false
}

function onToggle(group: FilterGroup, value: string, event: Event) {
  emit('toggle', group, value, (event.target as HTMLInputElement).checked)
}

function selectPrimary(label: string) {
  activePrimary.value = label
}

function primaryGroup(): FilterGroup {
  return props.areaData ? 'provinces' : props.group!
}
</script>

<template>
  <ul v-if="options" class="option-list">
    <li v-for="option in options" :key="option">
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
        <li
          v-for="item in primaryItems"
          :key="item.label"
          class="cascader-row"
          :class="{ active: activePrimary === item.label }"
        >
          <div class="cascader-item" @mouseenter="selectPrimary(item.label)" @click="selectPrimary(item.label)">
            <label class="cascader-check" @click.stop>
              <input
                type="checkbox"
                :checked="isChecked(primaryGroup(), item.label)"
                @change="onToggle(primaryGroup(), item.label, $event)"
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
        <li v-for="child in activeChildren" :key="`${activePrimary}-${child}`">
          <label class="cascader-item cascader-item--child">
            <input
              type="checkbox"
              :checked="isChecked(areaData ? 'cities' : group!, child)"
              @change="onToggle(areaData ? 'cities' : group!, child, $event)"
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
