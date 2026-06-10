<script setup lang="ts">
import type { FilterGroup, SelectedFilters, TreeNode } from '../types/case'
import { QUICK_CHIPS } from '../utils/caseUtils'
import TreeFilterField from './TreeFilterField.vue'

const props = defineProps<{
  query: string
  filterLabels: {
    area: string
    industry: string
    productMajor: string
    productMinor: string
  }
  selectedFilters: SelectedFilters
  provinceCities: Record<string, string[]>
  industryTreeData: TreeNode[]
  productMajorOptions: string[]
  productTreeData: TreeNode[]
  scaleMin: number | null
  scaleMax: number | null
  activeChip: string | null
}>()

const emit = defineEmits<{
  reset: []
  search: []
  toggleFilter: [group: FilterGroup, value: string, checked: boolean]
  chip: [value: string]
  scaleRange: [min: number | null, max: number | null]
}>()

function onScaleInput(field: 'min' | 'max', event: Event) {
  const raw = (event.target as HTMLInputElement).value.trim()
  const value = raw === '' ? null : Math.max(1, Number(raw) || 1)
  emit('scaleRange', field === 'min' ? value : props.scaleMin, field === 'max' ? value : props.scaleMax)
}
</script>

<template>
  <section class="panel filter-panel" aria-label="案例筛选">
    <div class="filters">
      <div class="search-row search-row--pending">
        <input
          class="query"
          :value="query"
          readonly
          placeholder="请简单描述你需要查询的案例，我会用AI魔法帮你快速查询"
          aria-label="自然语言搜索"
        />
        <button class="primary-button" type="button" disabled title="后期对接 Agent 平台">智能搜索</button>
      </div>

      <div class="chips" aria-label="搜索提示词">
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

      <TreeFilterField
        v-if="Object.keys(provinceCities).length"
        label="省市区"
        menu-id="area"
        :trigger-label="filterLabels.area"
        :area-data="provinceCities"
        :selected="selectedFilters"
        @toggle="(g, v, c) => emit('toggleFilter', g, v, c)"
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
      />
      <TreeFilterField
        v-if="productMajorOptions.length"
        label="产品大类"
        menu-id="product-major"
        group="product"
        :trigger-label="filterLabels.productMajor"
        :options="productMajorOptions"
        :selected="selectedFilters"
        @toggle="(g, v, c) => emit('toggleFilter', g, v, c)"
      />
      <TreeFilterField
        v-if="productTreeData.length"
        label="产品小类"
        menu-id="product-minor"
        group="product"
        :trigger-label="filterLabels.productMinor"
        :tree-data="productTreeData"
        :selected="selectedFilters"
        @toggle="(g, v, c) => emit('toggleFilter', g, v, c)"
      />
      <div class="field scale-field">
        <label for="scaleMin">规模</label>
        <div class="range-inputs">
          <input
            id="scaleMin"
            type="number"
            min="1"
            step="1"
            placeholder="最小值"
            :value="scaleMin ?? ''"
            @input="onScaleInput('min', $event)"
          />
          <span>~</span>
          <input
            id="scaleMax"
            type="number"
            min="1"
            step="1"
            placeholder="最大值"
            :value="scaleMax ?? ''"
            @input="onScaleInput('max', $event)"
          />
        </div>
      </div>

      <div class="filter-actions">
        <button class="primary-button" type="button" @click="emit('search')">搜索</button>
        <button class="plain-button" type="button" @click="emit('reset')">重置</button>
      </div>
    </div>
  </section>
</template>
