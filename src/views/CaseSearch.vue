<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import CaseDrawer from '../components/CaseDrawer.vue'
import CaseResultsPanel from '../components/CaseResultsPanel.vue'
import FilterPanel from '../components/FilterPanel.vue'
import ImSharePicker from '../components/ImSharePicker.vue'
import MobileFilterDrawer from '../components/MobileFilterDrawer.vue'
import { launchCaseShare, openCaseAttachmentInNewTab, prepareCaseShare } from '../composables/useCaseAttachment'
import { useCaseSearch } from '../composables/useCaseSearch'
import { useSharedBreakpoint } from '../composables/useBreakpoint'
import type { ImShareClient } from '../utils/imShare'

const {
  query,
  searchMode,
  smartSearchLoadingMeta,
  aiSummary,
  aiThinking,
  aiSummaryLoading,
  aiSummaryLoadingText,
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
  customerName,
  scaleMin,
  scaleMax,
  setScaleRange,
  activeChip,
  loading,
  error,
  toggleFilter,
  clearFilterField,
  resetAll,
  search,
  smartSearch,
  applyChip,
  setTypeFilter,
  setSort,
  goToPage,
  openDrawer,
  closeDrawer,
} = useCaseSearch()

const sharing = ref(false)
const shareNotice = ref<string | null>(null)
const imSharePickerOpen = ref(false)
const pendingShareFileName = ref<string | null>(null)
const mobileFiltersOpen = ref(false)
let viewSourceLock = false
const { isMobile } = useSharedBreakpoint()

function toggleMobileFilters() {
  mobileFiltersOpen.value = !mobileFiltersOpen.value
}

function closeMobileFilters() {
  mobileFiltersOpen.value = false
}

function onMobileSearch() {
  search()
  closeMobileFilters()
}

function onMobileReset() {
  resetAll()
  closeMobileFilters()
}

async function onShare() {
  if (!activeCase.value) return
  sharing.value = true
  error.value = null
  shareNotice.value = null
  pendingShareFileName.value = null
  try {
    const result = await prepareCaseShare(activeCase.value)
    if (result.status === 'need-client') {
      pendingShareFileName.value = result.fileName
      imSharePickerOpen.value = true
      return
    }
    const launched = launchCaseShare(result.client, result.fileName)
    shareNotice.value = launched.hint
  } catch (err) {
    error.value = err instanceof Error ? err.message : '分享失败'
  } finally {
    sharing.value = false
  }
}

function onImSharePick(client: ImShareClient) {
  imSharePickerOpen.value = false
  const fileName = pendingShareFileName.value
  if (!fileName) {
    error.value = '附件尚未就绪，请重新点击分享'
    return
  }
  const launched = launchCaseShare(client, fileName)
  shareNotice.value = launched.hint
  pendingShareFileName.value = null
}

function clearShareState() {
  imSharePickerOpen.value = false
  shareNotice.value = null
  pendingShareFileName.value = null
}

function closeImSharePicker() {
  clearShareState()
}

function dismissShareNotice() {
  shareNotice.value = null
}

function onCloseDrawer() {
  clearShareState()
  closeDrawer()
}

function onViewSource() {
  if (!activeCase.value || viewSourceLock) return
  viewSourceLock = true
  window.setTimeout(() => {
    viewSourceLock = false
  }, 800)
  error.value = null
  try {
    openCaseAttachmentInNewTab(activeCase.value)
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'PDF 打开失败'
  }
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    if (imSharePickerOpen.value) {
      closeImSharePicker()
      return
    }
    if (mobileFiltersOpen.value) {
      closeMobileFilters()
      return
    }
    onCloseDrawer()
  }
}

onMounted(() => window.addEventListener('keydown', onKeydown))
onUnmounted(() => window.removeEventListener('keydown', onKeydown))
</script>

<template>
  <main class="page">
    <div v-if="error" class="empty-visual" style="margin-bottom: 12px">{{ error }}</div>
    <div v-if="shareNotice" class="share-notice">
      <span>{{ shareNotice }}</span>
      <button class="share-notice-dismiss" type="button" aria-label="关闭提示" @click="dismissShareNotice">×</button>
    </div>
    <div class="shell">
      <h1 class="app-title">客户案例助手</h1>
      <FilterPanel
        :layout="isMobile ? 'search-only' : 'full'"
        :query="query"
        :search-mode="searchMode"
        :ai-summary="aiSummary"
        :ai-thinking="aiThinking"
        :ai-summary-loading="aiSummaryLoading"
        :ai-summary-loading-text="aiSummaryLoadingText"
        :filter-labels="filterLabels"
        :selected-filters="selectedFilters"
        :province-cities="provinceCities"
        :industry-tree-data="industryTreeData"
        :product-tree-data="productTreeData"
        :customer-name="customerName"
        :scale-min="scaleMin"
        :scale-max="scaleMax"
        :active-chip="activeChip"
        :searching="loading"
        @reset="resetAll"
        @search="search"
        @smart-search="smartSearch"
        @update:query="query = $event"
        @update:customer-name="customerName = $event"
        @chip="applyChip"
        @scale-range="setScaleRange"
        @toggle-filter="toggleFilter"
        @clear-filter="clearFilterField"
      />

      <MobileFilterDrawer
        v-if="isMobile"
        :open="mobileFiltersOpen"
        @close="closeMobileFilters"
        @search="onMobileSearch"
        @reset="onMobileReset"
      >
        <FilterPanel
          layout="filters-only"
          :query="query"
          :filter-labels="filterLabels"
          :selected-filters="selectedFilters"
          :province-cities="provinceCities"
          :industry-tree-data="industryTreeData"
          :product-tree-data="productTreeData"
          :customer-name="customerName"
          :scale-min="scaleMin"
          :scale-max="scaleMax"
          :active-chip="activeChip"
          @update:customer-name="customerName = $event"
          @scale-range="setScaleRange"
          @toggle-filter="toggleFilter"
          @clear-filter="clearFilterField"
        />
      </MobileFilterDrawer>

      <section class="content">
        <CaseResultsPanel
          :active-type-filter="activeTypeFilter"
          :result-meta="loading && searchMode === 'smart' ? smartSearchLoadingMeta : loading ? '加载中…' : resultMeta"
          :sort="sort"
          :page-items="pageItems"
          :current-page="currentPage"
          :page-count="pageCount"
          :total="totalCount"
          :active-case-id="activeCaseId"
          :display-scale="displayScale"
          :mobile-filters-open="mobileFiltersOpen"
          @type-filter="setTypeFilter"
          @sort="setSort"
          @open="openDrawer"
          @page="goToPage"
          @toggle-filters="toggleMobileFilters"
        />
      </section>
    </div>

    <CaseDrawer
      :open="drawerOpen"
      :item="activeCase"
      :display-scale="displayScale"
      :sharing="sharing"
      @close="onCloseDrawer"
      @view-source="onViewSource"
      @share="onShare"
    />

    <ImSharePicker
      :open="imSharePickerOpen"
      @close="closeImSharePicker"
      @pick="onImSharePick"
    />
  </main>
</template>
