<script setup lang="ts">
import { computed, ref } from 'vue'
import { useSharedBreakpoint } from '../composables/useBreakpoint'
import type { CaseItem, SortOption, TypeFilter } from '../types/case'
import { SORT_OPTIONS, buildVisiblePages } from '../utils/caseUtils'
import CaseCard from './CaseCard.vue'

const props = defineProps<{
  activeTypeFilter: TypeFilter
  resultMeta: string
  sort: SortOption
  pageItems: CaseItem[]
  currentPage: number
  pageCount: number
  total: number
  activeCaseId: number | null
  displayScale: (item: CaseItem) => string
  mobileFiltersOpen: boolean
}>()

const emit = defineEmits<{
  typeFilter: [value: TypeFilter]
  sort: [value: SortOption]
  open: [id: number]
  page: [value: number]
  toggleFilters: []
}>()

const { isMobile, isSmall } = useSharedBreakpoint()
const jumpInput = ref('')
const jumpOpen = ref(false)
const resultsHeadRef = ref<HTMLElement | null>(null)

const visiblePages = computed(() => buildVisiblePages(props.currentPage, props.pageCount))

const compactPagination = computed(() => isSmall.value && props.pageCount > 1)

function scrollToTop() {
  requestAnimationFrame(() => {
    resultsHeadRef.value?.scrollIntoView({ block: 'start' })
  })
}

function goToPage(page: number) {
  emit('page', page)
  scrollToTop()
}

function onJump(maxPage: number) {
  const target = Math.min(Math.max(Number(jumpInput.value) || 1, 1), maxPage)
  goToPage(target)
  jumpOpen.value = false
}

defineExpose({ scrollToTop })
</script>

<template>
  <section class="panel results" aria-label="搜索结果">
    <div ref="resultsHeadRef" class="results-head">
      <div class="results-head-main">
        <div class="results-tabs-row">
          <div class="result-tabs" aria-label="案例类型">
            <button
              class="result-tab"
              :class="{ active: activeTypeFilter === 'standard' }"
              type="button"
              @click="emit('typeFilter', 'standard')"
            >
              详细案例
            </button>
            <button
              class="result-tab"
              :class="{ active: activeTypeFilter === 'nonstandard' }"
              type="button"
              @click="emit('typeFilter', 'nonstandard')"
            >
              精简案例
            </button>
          </div>
          <button
            v-if="isMobile"
            class="mobile-filter-btn"
            :class="{ active: mobileFiltersOpen }"
            type="button"
            :aria-expanded="mobileFiltersOpen"
            @click="emit('toggleFilters')"
          >
            筛选
          </button>
        </div>
        <div class="result-copy">
          <p class="result-help">
            详细案例取自全国案例库，内容完整详实；精简案例：取自订单系统，无详细描述、内容精简
          </p>
          <p id="resultMeta">{{ resultMeta }}</p>
        </div>
      </div>
      <div class="sort-bar">
        <span class="sort-bar-label">排序</span>
        <select class="control" :value="sort" @change="emit('sort', ($event.target as HTMLSelectElement).value as SortOption)">
          <option v-for="option in SORT_OPTIONS" :key="option" :value="option">{{ option }}</option>
        </select>
      </div>
    </div>

    <div class="case-list">
      <div v-if="!pageItems.length" class="empty-visual">暂无匹配案例，请调整筛选条件。</div>
      <CaseCard
        v-for="item in pageItems"
        :key="item.id"
        :item="item"
        :active="activeCaseId === item.id"
        :clickable="activeTypeFilter === 'standard'"
        :display-scale="displayScale"
        @open="emit('open', $event)"
      />
    </div>

    <div class="pagination" :class="{ 'pagination--compact': compactPagination }">
      <span class="page-info">共 {{ total }} 条 / {{ pageCount }} 页</span>
      <button class="page-button" type="button" :disabled="currentPage === 1" @click="goToPage(currentPage - 1)">
        上一页
      </button>

      <template v-if="compactPagination">
        <button class="page-button active" type="button">{{ currentPage }}</button>
      </template>
      <template v-else>
        <button
          v-for="(token, index) in visiblePages"
          :key="token === 'ellipsis' ? `ellipsis-${index}` : token"
          class="page-button"
          :class="{ active: token !== 'ellipsis' && token === currentPage, 'page-ellipsis': token === 'ellipsis' }"
          type="button"
          :disabled="token === 'ellipsis'"
          @click="token !== 'ellipsis' && goToPage(token)"
        >
          {{ token === 'ellipsis' ? '…' : token }}
        </button>
      </template>

      <button
        class="page-button"
        type="button"
        :disabled="currentPage === pageCount"
        @click="goToPage(currentPage + 1)"
      >
        下一页
      </button>

      <template v-if="compactPagination">
        <button class="page-button page-jump-toggle" type="button" @click="jumpOpen = !jumpOpen">跳转</button>
        <span v-if="jumpOpen" class="page-jump page-jump--compact">
          <input
            v-model="jumpInput"
            type="number"
            min="1"
            :max="pageCount"
            :placeholder="String(currentPage)"
            @keydown.enter="onJump(pageCount)"
          />
          <button class="page-button" type="button" @click="onJump(pageCount)">确定</button>
        </span>
      </template>
      <span v-else class="page-jump">
        前往第
        <input
          v-model="jumpInput"
          type="number"
          min="1"
          :max="pageCount"
          :placeholder="String(currentPage)"
          @keydown.enter="onJump(pageCount)"
        />
        页
        <button class="page-button" type="button" @click="onJump(pageCount)">确定</button>
      </span>
    </div>
  </section>
</template>
