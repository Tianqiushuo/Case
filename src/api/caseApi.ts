import { CASE_API } from '../config/apiPaths'
import type { CaseItem, FilterGroup, SelectedFilters, SortOption, TreeNode, TypeFilter } from '../types/case'
import { handleCaseAuthFailure } from '../composables/useCaseAuth'
import { getCaseAuthToken } from '../utils/caseAuthToken'
import { resolveCaseApiBase } from '../utils/caseApiBase'
import { normalizeIndustryMajorIn } from '../utils/agentCaseSearch'
import { hierarchySelectionToApiTokens } from '../utils/filterSelection'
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
  detail_sections?: Array<{
    title: string
    content: string
    module_class: 'intro' | 'need' | 'solution' | 'effect'
  }> | null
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
  industryChildMap?: Map<string, string[]>
  productChildMap?: Map<string, string[]>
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
    detailSections: (raw.detail_sections || []).map((section) => ({
      title: section.title,
      content: section.content,
      moduleClass: section.module_class,
    })),
  }
}

function filtersPayload(
  selected: SelectedFilters,
  scaleMin: number | null,
  scaleMax: number | null,
  customerName?: string,
  industryChildMap?: Map<string, string[]>,
  productChildMap?: Map<string, string[]>,
) {
  const industry = industryChildMap
    ? hierarchySelectionToApiTokens(selected.industry, industryChildMap)
    : [...selected.industry]
  const product = productChildMap
    ? hierarchySelectionToApiTokens(selected.product, productChildMap)
    : [...selected.product]
  return {
    provinces: [...selected.provinces],
    cities: [...selected.cities],
    industry,
    product,
    scale: [...selected.scale],
    scale_min: scaleMin,
    scale_max: scaleMax,
    customer_name: (customerName || '').trim(),
  }
}

function formatApiError(status: number, text: string): string {
  const body = text.trim()
  if (body.startsWith('<!') || body.includes('<html')) {
    if (status === 404) {
      return '案例 API 未就绪（404）：基座 Flask 未注册 cases_proxy，或网关未将 /sf/ 转发到 Flask'
    }
    return `案例 API 异常（${status}），请稍后重试或联系管理员`
  }
  try {
    const json = JSON.parse(body) as {
      detail?: string | { message?: string }
      hint?: string
      dw_case_api_base?: string
    }
    if (status === 502) {
      const detail =
        typeof json.detail === 'string'
          ? json.detail
          : json.detail && typeof json.detail === 'object' && json.detail.message
            ? json.detail.message
            : ''
      const base = json.dw_case_api_base ? `（转发目标 ${json.dw_case_api_base}）` : ''
      if (detail.includes('案例 API 不可用') || detail.includes('Connection refused')) {
        return `案例 API 后端不可达（502）${base}：请确认 dw-case-api 流水线已部署，且 Flask 环境变量 DW_CASE_API_BASE 指向集群 Service`
      }
      return detail
        ? `案例 API 后端异常（502）${base}：${detail}`
        : `案例 API 后端异常（502）${base}：请确认 dw-case-api 已部署且 DW_CASE_API_BASE 已配置`
    }
    if (typeof json.detail === 'string') return json.detail
    if (json.detail && typeof json.detail === 'object' && json.detail.message) {
      return json.detail.message
    }
  } catch {
    // not json
  }
  return body || `请求失败: ${status}`
}

export class CaseApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'CaseApiError'
    this.status = status
  }
}

export function isCaseApiUnavailable(err: unknown): boolean {
  return err instanceof CaseApiError && (err.status === 404 || err.status === 502 || err.status === 503)
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getCaseAuthToken()
  const headers: Record<string, string> = {
    'Content-Type': 'application/json; charset=utf-8',
    ...(init?.headers as Record<string, string> | undefined),
  }
  if (token) headers['X-Case-Token'] = token

  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
  })
  if (response.status === 401) {
    let detail: { login_url?: string } | undefined
    try {
      const body = await response.json()
      detail = body?.detail
    } catch {
      detail = undefined
    }
    handleCaseAuthFailure(detail)
    throw new Error('登录已失效，正在跳转统一权限平台…')
  }
  if (!response.ok) {
    const text = await response.text()
    throw new CaseApiError(response.status, formatApiError(response.status, text))
  }
  return response.json() as Promise<T>
}

export interface CaseAuthSession {
  user_code: string
  user_name: string
  work_no: string
  office_name: string
  office_region: string | null
  issued_at: string
}

export async function fetchCaseAuthConfig() {
  return request<{ required: boolean; login_url: string }>(CASE_API.authConfig)
}

export async function fetchCaseAuthSession() {
  return request<CaseAuthSession>(CASE_API.authSession)
}

export function mapApiSearchResponse(data: ApiSearchResponse) {
  return {
    items: data.items.map(mapCaseItem),
    total: data.total,
    page: data.page,
    pageSize: data.page_size,
    pageCount: data.page_count,
    meta: data.meta,
  }
}

function mapSearchResponse(data: ApiSearchResponse) {
  return mapApiSearchResponse(data)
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
      params.industryChildMap,
      params.productChildMap,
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
  return mapSearchResponse(data)
}

export async function agentSqlSearchCases(params: {
  userText: string
  reasoning: string
  type: TypeFilter
  sort: SortOption
  page: number
  pageSize: number
  slots?: Record<string, unknown>
}) {
  const payload = {
    ...pickAgentSqlSlotFields(params.slots),
    user_text: params.userText,
    reasoning: params.reasoning,
    type: params.type,
    sort: params.sort,
    page: params.page,
    page_size: params.pageSize,
  }
  const data = await request<ApiSearchResponse>(CASE_API.agentSqlSearch, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return mapSearchResponse(data)
}

/** 仅合并 SQL 填槽字段；禁止 Agent 流里的 type:message 等元数据覆盖请求体 */
function pickAgentSqlSlotFields(slots?: Record<string, unknown>): Record<string, unknown> {
  if (!slots) return {}
  const allowed = [
    'province_core',
    'city_like',
    'industry_like',
    'industry_major_in',
    'product_filter',
    'solution_like',
    'requirements_like',
    'device_min',
    'device_max',
    'scale_bucket',
    'prestige_l2',
    'prestige_domain',
    'customer_like',
    'keyword',
  ] as const
  const out: Record<string, unknown> = {}
  for (const key of allowed) {
    const value = slots[key]
    if (value == null || value === '') continue
    if (key === 'industry_major_in') {
      const normalized = normalizeIndustryMajorIn(value)
      if (normalized?.length) out[key] = normalized
      continue
    }
    out[key] = value
  }
  return out
}

export async function smartSearchCases(params: {
  query: string
  type: TypeFilter
  sort: SortOption
  page: number
  pageSize: number
  sortReference?: { lat: number; lng: number }
}) {
  const payload = {
    query: params.query,
    type: params.type,
    sort: params.sort,
    page: params.page,
    page_size: params.pageSize,
    sort_reference: params.sortReference,
  }
  const data = await request<ApiSearchResponse>(CASE_API.smartSearch, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return mapSearchResponse(data)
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
