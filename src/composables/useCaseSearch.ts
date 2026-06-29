import { computed, onMounted, reactive, ref } from 'vue'
import { agentSmartSearchCases, type SmartSearchSlotCache } from '../api/agentApi'
import { fetchCaseDetail, fetchTaxonomyFilters, searchCases } from '../api/caseApi'
import { getCaseAiDevWorkNo } from '../config/caseAiDevMock'
import { ensureCaseAuth, useCaseAuthState } from './useCaseAuth'
import { PRODUCT_TREE_FALLBACK } from '../data/filterData'
import {
  collapseAreaLabels,
  collapseHierarchyLabels,
  normalizeHierarchySelection,
  toggleAreaValue,
  toggleHierarchyValue,
  treeToParentChildMap,
} from '../utils/filterSelection'
import { normalizeProductTree } from '../utils/productTree'
import { sanitizeProvinceCities } from '../utils/regionFilter'
import type { CaseItem, FilterGroup, SelectedFilters, SortOption, TreeNode, TypeFilter } from '../types/case'
import { getSortReference } from '../utils/distance'
import {
  FILTER_DEFAULTS,
  PAGE_SIZE,
  QUICK_CHIPS,
  displayScale,
  labelFromValues,
} from '../utils/caseUtils'
import { isUsableAgentSummary } from '../utils/agentCaseSearch'

type SearchMode = 'filter' | 'smart'

const QUERY_PLACEHOLDER = ''
const SEARCH_MODE_LABEL: Record<SearchMode, string> = {
  filter: '条件筛选',
  smart: '智能搜索',
}

const SMART_SEARCH_LOADING_META = '【智能搜索】AI检索中…'
const AI_SUMMARY_LOADING = '正在检索案例知识库并生成总结…'

function createEmptyFilters(): SelectedFilters {
  return {
    provinces: new Set(),
    cities: new Set(),
    industry: new Set(),
    product: new Set(),
    scale: new Set(),
  }
}

export function useCaseSearch() {
  const { session: authSession } = useCaseAuthState()
  const query = ref(QUERY_PLACEHOLDER)
  const searchMode = ref<SearchMode>('filter')
  const activeTypeFilter = ref<TypeFilter>('standard')
  const activeChip = ref<string | null>(null)
  const sort = ref<SortOption>('综合排序')
  const currentPage = ref(1)
  const scaleMin = ref<number | null>(null)
  const scaleMax = ref<number | null>(null)
  const customerName = ref('')
  const selectedFilters = reactive(createEmptyFilters())
  const activeCaseId = ref<number | null>(null)
  const drawerOpen = ref(false)
  const loading = ref(false)
  const error = ref<string | null>(null)

  const pageItems = ref<CaseItem[]>([])
  const totalCount = ref(0)
  const pageCount = ref(1)
  const resultMeta = ref('加载中…')
  const aiSummary = ref('')
  const aiThinking = ref('')
  const aiSummaryLoading = ref(false)

  const provinceCities = ref<Record<string, string[]>>({})
  const industryTreeData = ref<TreeNode[]>([])
  const productTreeData = ref<TreeNode[]>([])

  const industryChildMap = computed(() => treeToParentChildMap(industryTreeData.value))
  const productChildMap = computed(() => treeToParentChildMap(productTreeData.value))

  const filterLabels = computed(() => {
    const areaValues = collapseAreaLabels(
      selectedFilters.provinces,
      selectedFilters.cities,
      provinceCities.value,
    )
    const industryValues = collapseHierarchyLabels(selectedFilters.industry, industryChildMap.value)
    const productValues = collapseHierarchyLabels(selectedFilters.product, productChildMap.value)
    return {
      area: labelFromValues(areaValues, FILTER_DEFAULTS.area),
      industry: labelFromValues(industryValues, FILTER_DEFAULTS.industry),
      product: labelFromValues(productValues, FILTER_DEFAULTS.product),
      customerName: customerName.value.trim() || FILTER_DEFAULTS.customerName,
    }
  })

  const activeCase = ref<CaseItem | null>(null)
  let searchRequestSeq = 0

  type SmartSearchSession = {
    query: string
    slotCache: SmartSearchSlotCache
    aiSummary: string
  }
  const smartSearchSession = ref<SmartSearchSession | null>(null)

  function clearSmartSearchSession() {
    smartSearchSession.value = null
  }

  function canReuseSmartSearchSlots() {
    const text = query.value.trim()
    const session = smartSearchSession.value
    return searchMode.value === 'smart' && !!text && !!session?.slotCache && session.query === text
  }

  function applyProductTree(tree: TreeNode[]) {
    const normalized = normalizeProductTree(tree.length ? tree : [...PRODUCT_TREE_FALLBACK])
    productTreeData.value = normalized
  }

  async function loadTaxonomy() {
    try {
      const data = await fetchTaxonomyFilters()
      provinceCities.value = sanitizeProvinceCities(data.provinceCities)
      industryTreeData.value = data.industryTreeData
      applyProductTree(data.productTreeData)
    } catch (err) {
      error.value = err instanceof Error ? err.message : '筛选项加载失败'
      applyProductTree([])
    }
  }

  function formatResultMeta(mode: SearchMode, total: number, apiMeta?: string) {
    const prefix = `【${SEARCH_MODE_LABEL[mode]}】`
    if (apiMeta) return `${prefix}${apiMeta}`
    return `${prefix}匹配 ${total} 条`
  }

  async function refreshFilterResults() {
    const requestSeq = ++searchRequestSeq
    loading.value = true
    error.value = null
    try {
      const refCoords = getSortReference(selectedFilters)
      const data = await searchCases({
        query: '',
        queryActive: false,
        customerName: customerName.value,
        type: activeTypeFilter.value,
        selectedFilters,
        industryChildMap: industryChildMap.value,
        productChildMap: productChildMap.value,
        scaleMin: scaleMin.value,
        scaleMax: scaleMax.value,
        sort: sort.value,
        page: currentPage.value,
        pageSize: PAGE_SIZE,
        sortReference: { lat: refCoords[0], lng: refCoords[1] },
      })
      if (requestSeq !== searchRequestSeq) return
      pageItems.value = data.items
      totalCount.value = data.total
      pageCount.value = data.pageCount
      currentPage.value = data.page
      resultMeta.value = formatResultMeta('filter', data.total, data.meta.resultMeta)
    } catch (err) {
      if (requestSeq !== searchRequestSeq) return
      error.value = err instanceof Error ? err.message : '搜索失败'
      pageItems.value = []
      totalCount.value = 0
      pageCount.value = 1
      resultMeta.value = '【条件筛选】搜索失败，请稍后重试'
    } finally {
      if (requestSeq === searchRequestSeq) loading.value = false
    }
  }

  function resolveAgentUserCode(): string {
    const workNo = authSession.value?.work_no?.trim() || getCaseAiDevWorkNo() || ''
    if (!workNo) throw new Error('未获取到工号，请重新登录')
    return workNo
  }

  async function refreshSmartResultsPaginated() {
    const text = query.value.trim()
    const session = smartSearchSession.value
    if (!text || !session?.slotCache || session.query !== text) {
      return refreshSmartResults()
    }

    const requestSeq = ++searchRequestSeq
    loading.value = true
    error.value = null
    try {
      const data = await agentSmartSearchCases({
        userCode: resolveAgentUserCode(),
        query: text,
        type: activeTypeFilter.value,
        sort: sort.value,
        page: currentPage.value,
        pageSize: PAGE_SIZE,
        slotCache: session.slotCache,
      })
      if (requestSeq !== searchRequestSeq) return
      pageItems.value = data.items
      totalCount.value = data.total
      pageCount.value = data.pageCount
      currentPage.value = data.page
      aiSummary.value = session.aiSummary
      resultMeta.value = formatResultMeta('smart', data.total, data.meta.resultMeta)
    } catch (err) {
      if (requestSeq !== searchRequestSeq) return
      error.value = err instanceof Error ? err.message : '智能搜索失败'
      pageItems.value = []
      totalCount.value = 0
      pageCount.value = 1
      resultMeta.value = '【智能搜索】搜索失败，请稍后重试'
    } finally {
      if (requestSeq === searchRequestSeq) loading.value = false
    }
  }

  async function refreshSmartResults() {
    const text = query.value.trim()
    if (!text) {
      searchMode.value = 'filter'
      return refreshFilterResults()
    }

    clearSmartSearchSession()
    const requestSeq = ++searchRequestSeq
    loading.value = true
    error.value = null
    aiSummaryLoading.value = true
    aiSummary.value = ''
    aiThinking.value = ''
    resultMeta.value = SMART_SEARCH_LOADING_META
    try {
      const data = await agentSmartSearchCases({
        userCode: resolveAgentUserCode(),
        query: text,
        type: activeTypeFilter.value,
        sort: sort.value,
        page: currentPage.value,
        pageSize: PAGE_SIZE,
        onStreamProgress: (state) => {
          if (requestSeq !== searchRequestSeq) return
          if (state.phase === 'summary' && state.summary && isUsableAgentSummary(state.summary)) {
            aiThinking.value = ''
            aiSummary.value = state.summary
            return
          }
          if (state.phase === 'slots' || state.thinking) {
            aiThinking.value = state.thinking
            aiSummary.value = ''
          }
        },
      })
      if (requestSeq !== searchRequestSeq) return
      pageItems.value = data.items
      totalCount.value = data.total
      pageCount.value = data.pageCount
      currentPage.value = data.page
      const summaryText =
        (data.aiSummary && isUsableAgentSummary(data.aiSummary) ? data.aiSummary : null) ||
        (data.total > 0
          ? `已匹配 ${data.total} 条案例，详见下方列表。`
          : '未找到匹配案例，可尝试放宽筛选条件或调整描述。')
      aiSummary.value = summaryText
      if (data.slotCache) {
        smartSearchSession.value = {
          query: text,
          slotCache: data.slotCache,
          aiSummary: summaryText,
        }
      }
      resultMeta.value = formatResultMeta('smart', data.total, data.meta.resultMeta)
    } catch (err) {
      if (requestSeq !== searchRequestSeq) return
      error.value = err instanceof Error ? err.message : '智能搜索失败'
      pageItems.value = []
      totalCount.value = 0
      pageCount.value = 1
      aiSummary.value = ''
      aiThinking.value = ''
      resultMeta.value = '【智能搜索】搜索失败，请稍后重试'
    } finally {
      if (requestSeq === searchRequestSeq) {
        loading.value = false
        aiSummaryLoading.value = false
        aiThinking.value = ''
      }
    }
  }

  function refreshCurrentResults() {
    if (searchMode.value === 'smart') {
      if (canReuseSmartSearchSlots()) {
        return refreshSmartResultsPaginated()
      }
      return refreshSmartResults()
    }
    return refreshFilterResults()
  }

  async function refreshResults() {
    return refreshCurrentResults()
  }

  function replaceHierarchySelection(group: 'industry' | 'product', value: string, checked: boolean) {
    const childMap = group === 'industry' ? industryChildMap.value : productChildMap.value
    const next = new Set(selectedFilters[group])
    toggleHierarchyValue(next, childMap, value, checked)
    selectedFilters[group] = normalizeHierarchySelection(next, childMap)
  }

  function toggleFilter(group: FilterGroup, value: string, checked: boolean) {
    if (group === 'provinces' || group === 'cities') {
      toggleAreaValue(
        selectedFilters.provinces,
        selectedFilters.cities,
        provinceCities.value,
        group,
        value,
        checked,
      )
    } else if (group === 'industry') {
      replaceHierarchySelection('industry', value, checked)
    } else if (group === 'product') {
      replaceHierarchySelection('product', value, checked)
    } else if (checked) {
      selectedFilters[group].add(value)
    } else {
      selectedFilters[group].delete(value)
    }
  }

  function clearFilterField(field: 'area' | 'industry' | 'product') {
    if (field === 'area') {
      selectedFilters.provinces.clear()
      selectedFilters.cities.clear()
      return
    }
    selectedFilters[field].clear()
  }

  function clearFilters() {
    Object.values(selectedFilters).forEach((set) => set.clear())
    scaleMin.value = null
    scaleMax.value = null
    customerName.value = ''
  }

  function setScaleRange(min: number | null, max: number | null) {
    scaleMin.value = min
    scaleMax.value = max
  }

  function resetAll() {
    clearSmartSearchSession()
    clearFilters()
    query.value = QUERY_PLACEHOLDER
    searchMode.value = 'filter'
    activeTypeFilter.value = 'standard'
    activeChip.value = null
    sort.value = '综合排序'
    currentPage.value = 1
    aiSummary.value = ''
    aiThinking.value = ''
    aiSummaryLoading.value = false
    closeDrawer()
    refreshFilterResults()
  }

  function search() {
    clearSmartSearchSession()
    searchMode.value = 'filter'
    currentPage.value = 1
    aiSummary.value = ''
    aiThinking.value = ''
    aiSummaryLoading.value = false
    closeDrawer()
    refreshFilterResults()
  }

  async function smartSearch() {
    const text = query.value.trim()
    if (!text) return

    searchMode.value = 'smart'
    currentPage.value = 1
    closeDrawer()
    await refreshSmartResults()
  }

  function applyChip(chip: string) {
    activeChip.value = chip
    activeTypeFilter.value = 'standard'
    query.value = chip
    void smartSearch()
  }

  function setTypeFilter(type: TypeFilter) {
    activeTypeFilter.value = type
    if (type === 'nonstandard') closeDrawer()
    currentPage.value = 1
    refreshCurrentResults()
  }

  function setSort(value: SortOption) {
    sort.value = value
    currentPage.value = 1
    refreshCurrentResults()
  }

  function goToPage(page: number) {
    currentPage.value = Math.max(1, page)
    refreshCurrentResults()
  }

  async function openDrawer(id: number) {
    if (activeTypeFilter.value === 'nonstandard') return
    const preview = pageItems.value.find((item) => item.id === id)
    if (!preview || preview.type !== 'standard') return

    activeCaseId.value = id
    activeCase.value = preview
    drawerOpen.value = true
    error.value = null

    try {
      const item = await fetchCaseDetail(id)
      if (item.type !== 'standard') {
        closeDrawer()
        return
      }
      activeCase.value = item
    } catch (err) {
      error.value = err instanceof Error ? err.message : '详情加载失败'
      closeDrawer()
    }
  }

  function closeDrawer() {
    drawerOpen.value = false
    activeCaseId.value = null
    activeCase.value = null
  }

  onMounted(async () => {
    try {
      await ensureCaseAuth()
    } catch (err) {
      error.value = err instanceof Error ? err.message : '案例服务不可用'
      resultMeta.value = '服务不可用'
      return
    }
    await loadTaxonomy()
    await refreshFilterResults()
  })

  return {
  query,
  searchMode,
  smartSearchLoadingMeta: SMART_SEARCH_LOADING_META,
  aiSummaryLoadingText: AI_SUMMARY_LOADING,
  aiSummary,
  aiThinking,
  aiSummaryLoading,
    queryExample: QUERY_PLACEHOLDER,
    quickChips: QUICK_CHIPS,
    activeTypeFilter,
    activeChip,
    sort,
    currentPage,
    selectedFilters,
    filterLabels,
    provinceCities,
    industryTreeData,
    productTreeData,
    customerName,
    scaleMin,
    scaleMax,
    setScaleRange,
    totalCount,
    pageCount,
    pageItems,
    resultMeta,
    activeCase,
    activeCaseId,
    drawerOpen,
    loading,
    error,
    displayScale,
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
    refreshResults,
  }
}
