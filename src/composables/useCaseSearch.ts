import { computed, onMounted, reactive, ref } from 'vue'
import { fetchCaseDetail, fetchTaxonomyFilters, searchCases } from '../api/caseApi'
import { PRODUCT_TREE_FALLBACK } from '../data/filterData'
import { filterProductTreeByMajors, normalizeProductTree, productMajorOptions } from '../utils/productTree'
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

const QUERY_PLACEHOLDER = ''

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
  const query = ref(QUERY_PLACEHOLDER)
  const queryActive = ref(false)
  const activeTypeFilter = ref<TypeFilter>('standard')
  const activeChip = ref<string | null>(null)
  const sort = ref<SortOption>('综合排序')
  const currentPage = ref(1)
  const scaleMin = ref<number | null>(null)
  const scaleMax = ref<number | null>(null)
  const selectedFilters = reactive(createEmptyFilters())
  const activeCaseId = ref<number | null>(null)
  const drawerOpen = ref(false)
  const loading = ref(false)
  const error = ref<string | null>(null)

  const pageItems = ref<CaseItem[]>([])
  const totalCount = ref(0)
  const pageCount = ref(1)
  const resultMeta = ref('加载中…')

  const provinceCities = ref<Record<string, string[]>>({})
  const industryTreeData = ref<TreeNode[]>([])
  const productTreeData = ref<TreeNode[]>([])

  const productMajorSet = computed(() => new Set(productTreeData.value.map((node) => node.label)))
  const productMinorSet = computed(() => {
    const minors = new Set<string>()
    for (const node of productTreeData.value) {
      for (const child of node.children) {
        if (typeof child === 'string') minors.add(child)
      }
    }
    return minors
  })

  const productMajorOptionsList = computed(() => productMajorOptions(productTreeData.value))

  const selectedProductMajors = computed(() =>
    [...selectedFilters.product].filter((value) => productMajorSet.value.has(value)),
  )

  const productMinorTreeData = computed(() =>
    filterProductTreeByMajors(productTreeData.value, selectedProductMajors.value),
  )

  function pruneInvalidProductMinors() {
    const majors = selectedProductMajors.value
    if (!majors.length) return
    const allowedMinors = new Set<string>()
    for (const node of filterProductTreeByMajors(productTreeData.value, majors)) {
      for (const child of node.children) {
        if (typeof child === 'string') allowedMinors.add(child)
      }
    }
    for (const value of [...selectedFilters.product]) {
      if (productMinorSet.value.has(value) && !allowedMinors.has(value)) {
        selectedFilters.product.delete(value)
      }
    }
  }

  const filterLabels = computed(() => {
    const areaValues = [...selectedFilters.provinces, ...selectedFilters.cities]
    const productValues = [...selectedFilters.product]
    return {
      area: labelFromValues(areaValues, FILTER_DEFAULTS.area),
      industry: labelFromValues([...selectedFilters.industry], FILTER_DEFAULTS.industry),
      productMajor: labelFromValues(
        productValues.filter((value) => productMajorSet.value.has(value)),
        FILTER_DEFAULTS.productMajor,
      ),
      productMinor: labelFromValues(
        productValues.filter((value) => productMinorSet.value.has(value)),
        FILTER_DEFAULTS.productMinor,
      ),
    }
  })

  const activeCase = ref<CaseItem | null>(null)
  let searchRequestSeq = 0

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

  async function refreshResults() {
    const requestSeq = ++searchRequestSeq
    loading.value = true
    error.value = null
    try {
      const refCoords = getSortReference(selectedFilters)
      const data = await searchCases({
        query: query.value,
        queryActive: queryActive.value,
        type: activeTypeFilter.value,
        selectedFilters,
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
      resultMeta.value = data.meta.resultMeta || `匹配 ${data.total} 条`
    } catch (err) {
      if (requestSeq !== searchRequestSeq) return
      error.value = err instanceof Error ? err.message : '搜索失败'
      pageItems.value = []
      totalCount.value = 0
      pageCount.value = 1
      resultMeta.value = '搜索失败，请稍后重试'
    } finally {
      if (requestSeq === searchRequestSeq) loading.value = false
    }
  }

  function toggleFilter(group: FilterGroup, value: string, checked: boolean) {
    if (checked) selectedFilters[group].add(value)
    else selectedFilters[group].delete(value)
    if (group === 'product' && productMajorSet.value.has(value)) {
      pruneInvalidProductMinors()
    }
    if (group === 'provinces' || group === 'cities') {
      currentPage.value = 1
      refreshResults()
    }
  }

  function clearFilters() {
    Object.values(selectedFilters).forEach((set) => set.clear())
    scaleMin.value = null
    scaleMax.value = null
  }

  function setScaleRange(min: number | null, max: number | null) {
    scaleMin.value = min
    scaleMax.value = max
  }

  function resetAll() {
    clearFilters()
    query.value = QUERY_PLACEHOLDER
    queryActive.value = false
    activeTypeFilter.value = 'standard'
    activeChip.value = null
    sort.value = '综合排序'
    currentPage.value = 1
    closeDrawer()
    refreshResults()
  }

  function search() {
    queryActive.value = false
    currentPage.value = 1
    refreshResults()
  }

  function smartSearch() {
    queryActive.value = Boolean(query.value.trim())
    currentPage.value = 1
    refreshResults()
  }

  function applyChip(chip: string) {
    activeChip.value = chip
    activeTypeFilter.value = 'standard'
    query.value = chip
    queryActive.value = true
    currentPage.value = 1
    refreshResults()
  }

  function setTypeFilter(type: TypeFilter) {
    activeTypeFilter.value = type
    if (type === 'nonstandard') closeDrawer()
    currentPage.value = 1
    refreshResults()
  }

  function setSort(value: SortOption) {
    sort.value = value
    currentPage.value = 1
    refreshResults()
  }

  function goToPage(page: number) {
    currentPage.value = Math.max(1, page)
    refreshResults()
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
    await loadTaxonomy()
    await refreshResults()
  })

  return {
    query,
    queryActive,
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
    productMinorTreeData,
    productMajorOptionsList,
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
