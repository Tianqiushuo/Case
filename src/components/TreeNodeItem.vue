<script setup lang="ts">
import type { FilterGroup, TreeNode } from '../types/case'
import { hierarchyChildKey } from '../utils/filterSelection'

defineOptions({ name: 'TreeNodeItem' })

const props = defineProps<{
  node: TreeNode | string
  group: FilterGroup
  nodeKey: string
  collapsedNodes: Set<string>
  selected: Record<FilterGroup, Set<string>>
  root?: boolean
  parentLabel?: string
}>()

const emit = defineEmits<{
  toggle: [group: FilterGroup, value: string, checked: boolean]
  toggleNode: [key: string]
}>()

function isCollapsed() {
  if (props.root) return false
  return !props.collapsedNodes.has(props.nodeKey)
}

function selectionValue(label: string) {
  if (props.parentLabel) return hierarchyChildKey(props.parentLabel, label)
  return label
}

function isChecked(value: string) {
  const key = selectionValue(value)
  if (props.parentLabel && props.selected[props.group]?.has(props.parentLabel)) return true
  return props.selected[props.group]?.has(key) ?? false
}

function onCheck(value: string, event: Event) {
  emit('toggle', props.group, selectionValue(value), (event.target as HTMLInputElement).checked)
}
</script>

<template>
  <li class="tree-node" :class="{ collapsed: isCollapsed() }">
    <template v-if="typeof node === 'string'">
      <div class="tree-item">
        <span class="tree-spacer" />
        <label class="check-line">
          <input type="checkbox" :checked="isChecked(node)" @change="onCheck(node, $event)" />
          <span>{{ node }}</span>
        </label>
      </div>
    </template>
    <template v-else>
      <div class="tree-item">
        <button
          class="tree-toggle"
          type="button"
          aria-label="展开或收起"
          @click="emit('toggleNode', nodeKey)"
        />
        <label class="check-line">
          <input type="checkbox" :checked="isChecked(node.label)" @change="onCheck(node.label, $event)" />
          <span>{{ node.label }}</span>
        </label>
      </div>
      <ul>
        <TreeNodeItem
          v-for="(child, index) in node.children"
          :key="`${nodeKey}/${typeof child === 'string' ? child : child.label}-${index}`"
          :node="child"
          :group="group"
          :node-key="`${nodeKey}/${typeof child === 'string' ? child : child.label}-${index}`"
          :parent-label="typeof child === 'string' ? node.label : undefined"
          :collapsed-nodes="collapsedNodes"
          :selected="selected"
          @toggle="(g, v, c) => emit('toggle', g, v, c)"
          @toggle-node="(k) => emit('toggleNode', k)"
        />
      </ul>
    </template>
  </li>
</template>
