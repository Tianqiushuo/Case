import { CASE_API } from '../config/apiPaths'
import type { CaseItem, FilterGroup, SelectedFilters, SortOption, TreeNode, TypeFilter } from '../types/case'
import { resolveCaseApiBase } from '../utils/caseApiBase'
import { normalizeProductTree } from '../utils/productTree'

const API_BASE = resolveCaseApiBase()

interface ApiCaseItem {
  id: number
  name: string
  type: 'standard' | 'nonstandard'
  province: string
  city: string
  region?: string
  industry: string
  product: string
  product_affiliation?: Array<{ major: string; minor: string }>
  scale_number: number
  scale: string
  scale_display: string
  fame: string
  image_ready: boolean
  summary: string
  value?: string
  tags?: string[]
  source?: string
  updated_at?: string
  project_time?: string
  sales_owner?: string
  project_background?: string | null
  requirements?: string | null
  solution?: string | null
  image_path?: string | null
}

interface ApiSearchResponse {
  items: ApiCaseItem[]
  total: number
  page: number
  page_size: number
  page_count: number
  meta: Record<string, string>
}

interface ApiTaxonomyResponse {
  areas: Record<string, string[]>
  industries: Array<TreeNode | string>
  products: Array<TreeNode | string>
  scale_options: string[]
}

export interface SearchParams {
  query: string
  queryActive: boolean
  customerName?: string
  type: TypeFilter
  selectedFilters: SelectedFilters
  scaleMin?: number | null
  scaleMax?: number | null
  sort: SortOption
  page: number
  pageSize: number
  sortReference?: { lat: number; lng: number }
}

function mapCaseItem(raw: ApiCaseItem): CaseItem {
  return {
    id: raw.id,
    name: raw.name,
    type: raw.type,
    province: raw.province,
    city: raw.city,
    region: raw.region || `${raw.province} / ${raw.city}`,
    industry: raw.industry,
    product: raw.product,
    productAffiliation: (raw.product_affiliation || []).map((entry) => ({
      major: entry.major || '',
      minor: entry.minor || '',
    })),
    scaleNumber: raw.scale_number,
    scale: raw.scale,
    scaleDisplay: raw.scale_display,
    fame: raw.fame,
    imageReady: raw.image_ready,
    summary: raw.summary,
    value: raw.value || '',
    tags: raw.tags || [],
    source: raw.source || '',
    updatedAt: raw.updated_at || '',
    projectTime: raw.project_time || undefined,
    salesOwner: raw.sales_owner || undefined,
    projectBackground: raw.project_background || undefined,
    requirements: raw.requirements || undefined,
    solution: raw.solution || undefined,
    imagePath: raw.image_path || undefined,
  }
}

function filtersPayload(
  selected: SelectedFilters,
  scaleMin: number | null,
  scaleMax: number | null,
  customerName?: string,
) {
  return {
    provinces: [...selected.provinces],
    cities: [...selected.cities],
    industry: [...selected.industry],
    product: [...selected.product],
    scale: [...selected.scale],
    scale_min: scaleMin,
    scale_max: scaleMax,
    customer_name: (customerName || '').trim(),
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json; charset=utf-8', ...(init?.headers || {}) },
    ...init,
  })
  if (!response.ok) {
    const text = await response.text()
    throw new Error(text || `请求失败: ${response.status}`)
  }
  return response.json() as Promise<T>
}

export async function searchCases(params: SearchParams) {
  const payload = {
    query: params.query,
    query_active: params.queryActive,
    type: params.type,
    filters: filtersPayload(
      params.selectedFilters,
      params.scaleMin ?? null,
      params.scaleMax ?? null,
      params.customerName,
    ),
    sort: params.sort,
    page: params.page,
    page_size: params.pageSize,
    sort_reference: params.sortReference,
  }
  const data = await request<ApiSearchResponse>(CASE_API.search, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return {
    items: data.items.map(mapCaseItem),
    total: data.total,
    page: data.page,
    pageSize: data.page_size,
    pageCount: data.page_count,
    meta: data.meta,
  }
}

export async function fetchCaseDetail(id: number): Promise<CaseItem> {
  const data = await request<ApiCaseItem>(CASE_API.byId(id))
  return mapCaseItem(data)
}

function normalizeTreeNodes(items: Array<TreeNode | string>): TreeNode[] {
  return items.map((item) =>
    typeof item === 'string' ? { label: item, children: [] as string[] } : item,
  ) as TreeNode[]
}

export async function fetchTaxonomyFilters() {
  const data = await request<ApiTaxonomyResponse>(CASE_API.taxonomyFilters)
  return {
    provinceCities: data.areas,
    industryTreeData: normalizeTreeNodes(data.industries),
    productTreeData: normalizeProductTree(data.products as Array<TreeNode | string | Record<string, unknown>>),
    scaleOptions: data.scale_options,
  }
}

export type { FilterGroup }
