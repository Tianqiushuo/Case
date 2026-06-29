<script setup lang="ts">
import { computed } from 'vue'
import type { FilterGroup, SelectedFilters, TreeNode } from '../types/case'
import { QUICK_CHIPS } from '../utils/caseUtils'
import TreeFilterField from './TreeFilterField.vue'

const props = defineProps<{
  query: string
  filterLabels: {
    area: string
    industry: string
    product: string
    customerName: string
  }
  customerName: string
  selectedFilters: SelectedFilters
  provinceCities: Record<string, string[]>
  industryTreeData: TreeNode[]
  productTreeData: TreeNode[]
  scaleMin: number | null
  scaleMax: number | null
  activeChip: string | null
  searching?: boolean
  layout?: 'full' | 'search-only' | 'filters-only'
  searchMode?: 'filter' | 'smart'
  aiSummary?: string
  aiThinking?: string
  aiSummaryLoading?: boolean
  aiSummaryLoadingText?: string
}>()

const emit = defineEmits<{
  reset: []
  search: []
  smartSearch: []
  'update:query': [value: string]
  'update:customerName': [value: string]
  toggleFilter: [group: FilterGroup, value: string, checked: boolean]
  clearFilter: [field: 'area' | 'industry' | 'product']
  chip: [value: string]
  scaleRange: [min: number | null, max: number | null]
}>()

const panelLayout = computed(() => props.layout ?? 'full')
const showSearchRow = computed(() => panelLayout.value !== 'filters-only')
const showChips = computed(
  () => panelLayout.value === 'full' && props.searchMode !== 'smart' && !props.aiSummaryLoading,
)
const showManualFilters = computed(() => panelLayout.value !== 'search-only')
const showInlineActions = computed(() => panelLayout.value === 'full')
const showAiReply = computed(
  () =>
    panelLayout.value !== 'filters-only' &&
    props.searchMode === 'smart' &&
    Boolean(props.aiSummaryLoading || props.aiSummary || props.aiThinking),
)
const aiReplyMode = computed<'thinking' | 'summary' | 'loading'>(() => {
  if (props.aiThinking) return 'thinking'
  if (props.aiSummary) return 'summary'
  return 'loading'
})
const aiReplyLabel = computed(() =>
  aiReplyMode.value === 'thinking' ? 'AI 思考过程' : 'AI 检索总结',
)
const aiReplyText = computed(() => {
  if (props.aiThinking) return props.aiThinking
  if (props.aiSummaryLoading && !props.aiSummary) {
    return props.aiSummaryLoadingText || '正在检索案例…'
  }
  return props.aiSummary || ''
})

function onQueryInput(event: Event) {
  emit('update:query', (event.target as HTMLInputElement).value)
}

function onScaleInput(event: Event) {
  const raw = (event.target as HTMLInputElement).value.trim()
  const value = raw === '' ? null : Math.max(1, Number(raw) || 1)
  emit('scaleRange', value, null)
}
</script>

<template>
  <section
    class="panel filter-panel"
    :class="{ 'filter-panel--filters-only': panelLayout === 'filters-only' }"
    aria-label="案例筛选"
  >
    <div class="filters">
      <div v-if="showSearchRow" class="search-row">
        <input
          class="query"
          :value="query"
          placeholder="请简单描述你需要查询的案例，我会用AI魔法帮你快速查询"
          aria-label="自然语言搜索"
          @input="onQueryInput"
          @keydown.enter.prevent="emit('smartSearch')"
        />
        <button
          class="primary-button"
          type="button"
          :disabled="searching"
          @click="emit('smartSearch')"
        >
          智能搜索
        </button>
      </div>

      <div
        v-if="showAiReply"
        class="ai-reply-panel"
        :class="{ 'ai-reply-panel--thinking': aiReplyMode === 'thinking' }"
        aria-live="polite"
        :aria-label="aiReplyLabel"
      >
        <p class="ai-reply-label">{{ aiReplyLabel }}</p>
        <div class="ai-reply-body" :class="{ 'ai-reply-body--thinking': aiReplyMode === 'thinking' }">
          <p class="ai-reply-text">{{ aiReplyText }}</p>
        </div>
      </div>

      <div v-else-if="showChips" class="chips" aria-label="搜索提示词">
        <button
          v-for="chip in QUICK_CHIPS"
          :key="chip"
          class="chip"
          :class="{ active: activeChip === chip }"
          type="button"
          @click="emit('chip', chip)"
        >
          {{ chip }}
        </button>
      </div>

      <div v-if="showManualFilters" class="manual-filters">
        <TreeFilterField
          v-if="Object.keys(provinceCities).length"
          label="省市区"
          menu-id="area"
          :trigger-label="filterLabels.area"
          :area-data="provinceCities"
          :selected="selectedFilters"
          @toggle="(g, v, c) => emit('toggleFilter', g, v, c)"
          @clear="emit('clearFilter', 'area')"
        />
        <TreeFilterField
          v-if="industryTreeData.length"
          label="行业"
          menu-id="industry"
          group="industry"
          :trigger-label="filterLabels.industry"
          :tree-data="industryTreeData"
          :selected="selectedFilters"
          @toggle="(g, v, c) => emit('toggleFilter', g, v, c)"
          @clear="emit('clearFilter', 'industry')"
        />
        <TreeFilterField
          v-if="productTreeData.length"
          label="产品分类"
          menu-id="product"
          group="product"
          :trigger-label="filterLabels.product"
          :tree-data="productTreeData"
          :selected="selectedFilters"
          @toggle="(g, v, c) => emit('toggleFilter', g, v, c)"
          @clear="emit('clearFilter', 'product')"
        />
        <div class="field customer-name-field">
          <label for="customerName">客户名</label>
          <input
            id="customerName"
            class="customer-name-input"
            type="search"
            :value="customerName"
            :placeholder="filterLabels.customerName"
            @input="emit('update:customerName', ($event.target as HTMLInputElement).value)"
            @keydown.enter.prevent="emit('search')"
          />
        </div>
        <div class="field scale-field">
          <label for="scaleMin">规模</label>
          <input
            id="scaleMin"
            class="scale-min-input"
            type="number"
            min="1"
            step="1"
            placeholder="最小值 单位：台（销售量）"
            :value="scaleMin ?? ''"
            @input="onScaleInput($event)"
          />
        </div>

        <div v-if="showInlineActions" class="filter-actions">
          <button class="primary-button" type="button" @click="emit('search')">条件搜索</button>
          <button class="plain-button" type="button" @click="emit('reset')">重置</button>
        </div>
      </div>
    </div>
  </section>
</template>
