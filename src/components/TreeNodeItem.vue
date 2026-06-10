<script setup lang="ts">
import type { FilterGroup, TreeNode } from '../types/case'

defineOptions({ name: 'TreeNodeItem' })

const props = defineProps<{
  node: TreeNode | string
  group: FilterGroup
  nodeKey: string
  collapsedNodes: Set<string>
  selected: Record<FilterGroup, Set<string>>
  root?: boolean
}>()

const emit = defineEmits<{
  toggle: [group: FilterGroup, value: string, checked: boolean]
  toggleNode: [key: string]
}>()

function isCollapsed() {
  if (props.root) return false
  return !props.collapsedNodes.has(props.nodeKey)
}

function isChecked(value: string) {
  return props.selected[props.group]?.has(value) ?? false
}

function onCheck(value: string, event: Event) {
  emit('toggle', props.group, value, (event.target as HTMLInputElement).checked)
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
          :collapsed-nodes="collapsedNodes"
          :selected="selected"
          @toggle="(g, v, c) => emit('toggle', g, v, c)"
          @toggle-node="(k) => emit('toggleNode', k)"
        />
      </ul>
    </template>
  </li>
</template>
