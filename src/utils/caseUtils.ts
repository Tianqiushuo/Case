import type { CaseItem, SelectedFilters, SortOption, TreeNode } from '../types/case'
import { caseDistanceKm, getSortReference } from './distance'

export const PAGE_SIZE = 10

export const FILTER_DEFAULTS = {
  area: '请选择省市区（可多选）',
  industry: '请选择行业（可多选）',
  productMajor: '请选择产品大类（可多选）',
  productMinor: '请选择产品小类（可多选）',
  scale: '全部规模',
} as const

export const SCALE_OPTIONS = ['100个以下', '100-500个', '500-1000个', '1000个以上'] as const

export const QUICK_CHIPS = [
  '公司白酒行业有哪些案例？',
  '公司有无芯片封装公司案例？',
  '超过1000个以上AP的金融案例有哪些？',
  '医疗行业高密无线案例有哪些？',
  '精简案例',
] as const

export const SORT_OPTIONS: SortOption[] = ['按照规模排序', '按照距离排序']

export type PageToken = number | 'ellipsis'

/** 分页页码：页数少时全展示，页数多时折叠为 1 … 4 5 6 … 100 */
export function buildVisiblePages(currentPage: number, pageCount: number): PageToken[] {
  if (pageCount <= 1) return pageCount === 1 ? [1] : []
  if (pageCount <= 7) {
    return Array.from({ length: pageCount }, (_, index) => index + 1)
  }

  const pages = new Set<number>([1, pageCount, currentPage, currentPage - 1, currentPage + 1])
  if (currentPage <= 4) {
    for (let page = 2; page <= 5; page += 1) pages.add(page)
  }
  if (currentPage >= pageCount - 3) {
    for (let page = pageCount - 4; page < pageCount; page += 1) pages.add(page)
  }

  const sorted = [...pages].filter((page) => page >= 1 && page <= pageCount).sort((a, b) => a - b)
  const tokens: PageToken[] = []
  sorted.forEach((page, index) => {
    if (index > 0 && page - sorted[index - 1]! > 1) tokens.push('ellipsis')
    tokens.push(page)
  })
  return tokens
}

export function collectTreeLabels(node: TreeNode | string): string[] {
  if (typeof node === 'string') return [node]
  return [node.label, ...node.children.flatMap(collectTreeLabels)]
}

export function buildTreeMatchMap(nodes: TreeNode[]): Map<string, string[]> {
  const map = new Map<string, string[]>()
  const walk = (node: TreeNode | string) => {
    if (typeof node === 'string') {
      map.set(node, [node])
      return
    }
    map.set(node.label, collectTreeLabels(node))
    node.children.forEach(walk)
  }
  nodes.forEach(walk)
  return map
}

export function approximateScale(scaleNumber: number, fallback = ''): string {
  if (!Number.isFinite(scaleNumber)) return fallback
  if (scaleNumber < 100) return '100以下'
  return `${Math.floor(scaleNumber / 100) * 100}+`
}

export function displayScale(item: Pick<CaseItem, 'scaleDisplay' | 'scaleNumber' | 'scale'>): string {
  return item.scaleDisplay || approximateScale(item.scaleNumber, item.scale)
}

export function labelFromValues(values: string[], fallback: string): string {
  if (!values.length) return fallback
  if (values.length <= 2) return values.join('、')
  return `${values.slice(0, 2).join('、')}等${values.length}项`
}

export function normalizeQuery(value: string): string {
  return value
    .replace(/[？?]/g, '')
    .replace(/公司/g, '')
    .replace(/有哪些/g, '')
    .replace(/有无/g, '')
    .replace(/案例/g, '')
    .replace(/以上/g, '')
    .trim()
}

export function treeFilterMatch(
  selectedValues: Set<string>,
  matchMap: Map<string, string[]>,
  targetValue: string,
): boolean {
  if (!selectedValues.size) return true
  return [...selectedValues].some((value) =>
    (matchMap.get(value) || [value]).some((matchValue) => targetValue.includes(matchValue)),
  )
}

export function sortCases(items: CaseItem[], sort: SortOption, selectedFilters?: SelectedFilters): CaseItem[] {
  if (sort === '按照规模排序') return [...items].sort((a, b) => b.scaleNumber - a.scaleNumber)
  if (sort === '按照距离排序') {
    const reference = getSortReference(
      selectedFilters ?? { provinces: new Set(), cities: new Set(), industry: new Set(), product: new Set(), scale: new Set() },
    )
    return [...items].sort(
      (a, b) => caseDistanceKm(a, reference) - caseDistanceKm(b, reference) || b.scaleNumber - a.scaleNumber,
    )
  }
  return [...items]
}
