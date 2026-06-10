<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import CaseDrawer from '../components/CaseDrawer.vue'
import CaseResultsPanel from '../components/CaseResultsPanel.vue'
import FilterPanel from '../components/FilterPanel.vue'
import { downloadCaseAttachment, openCaseAttachmentInNewTab } from '../composables/useCaseAttachment'
import { useCaseSearch } from '../composables/useCaseSearch'

const {
  query,
  filterLabels,
  selectedFilters,
  activeTypeFilter,
  resultMeta,
  sort,
  pageItems,
  currentPage,
  pageCount,
  totalCount,
  activeCaseId,
  activeCase,
  drawerOpen,
  displayScale,
  provinceCities,
  industryTreeData,
  productTreeData,
  productMajorOptionsList,
  scaleMin,
  scaleMax,
  setScaleRange,
  activeChip,
  loading,
  error,
  toggleFilter,
  resetAll,
  search,
  applyChip,
  setTypeFilter,
  setSort,
  goToPage,
  openDrawer,
  closeDrawer,
} = useCaseSearch()

const downloading = ref(false)

async function onShare() {
  if (!activeCase.value) return
  downloading.value = true
  error.value = null
  try {
    await downloadCaseAttachment(activeCase.value)
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'PDF 下载失败'
  } finally {
    downloading.value = false
  }
}

function onViewSource() {
  if (!activeCase.value) return
  error.value = null
  try {
    openCaseAttachmentInNewTab(activeCase.value)
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'PDF 打开失败'
  }
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') closeDrawer()
}

onMounted(() => window.addEventListener('keydown', onKeydown))
onUnmounted(() => window.removeEventListener('keydown', onKeydown))
</script>

<template>
  <main class="page">
    <div v-if="error" class="empty-visual" style="margin-bottom: 12px">{{ error }}</div>
    <div class="shell">
      <h1 class="app-title">客户案例助手</h1>
      <FilterPanel
        :query="query"
        :filter-labels="filterLabels"
        :selected-filters="selectedFilters"
        :province-cities="provinceCities"
        :industry-tree-data="industryTreeData"
        :product-major-options="productMajorOptionsList"
        :product-tree-data="productTreeData"
        :scale-min="scaleMin"
        :scale-max="scaleMax"
        :active-chip="activeChip"
        @reset="resetAll"
        @search="search"
        @chip="applyChip"
        @scale-range="setScaleRange"
        @toggle-filter="toggleFilter"
      />

      <section class="content">
        <CaseResultsPanel
          :active-type-filter="activeTypeFilter"
          :result-meta="loading ? '加载中…' : resultMeta"
          :sort="sort"
          :page-items="pageItems"
          :current-page="currentPage"
          :page-count="pageCount"
          :total="totalCount"
          :active-case-id="activeCaseId"
          :display-scale="displayScale"
          @type-filter="setTypeFilter"
          @sort="setSort"
          @open="openDrawer"
          @page="goToPage"
        />
      </section>
    </div>

    <CaseDrawer
      :open="drawerOpen"
      :item="activeCase"
      :display-scale="displayScale"
      :downloading="downloading"
      @close="closeDrawer"
      @view-source="onViewSource"
      @share="onShare"
    />
  </main>
</template>
