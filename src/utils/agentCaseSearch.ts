/** 从广场 Agent 流式响应中提取案例检索结果（tool/sql-search 或 case_cards 块）。 */

export interface AgentCaseSearchPayload {
  items: unknown[]
  total: number
  page?: number
  page_size?: number
  page_count?: number
  meta?: Record<string, string>
}

function isCaseSearchPayload(value: unknown): value is AgentCaseSearchPayload {
  if (!value || typeof value !== 'object') return false
  const obj = value as Record<string, unknown>
  return Array.isArray(obj.items) && typeof obj.total === 'number'
}

function tryParseJson(text: string): unknown | null {
  try {
    return JSON.parse(text)
  } catch {
    return null
  }
}

function collectJsonObjects(raw: string): unknown[] {
  const found: unknown[] = []
  let depth = 0
  let start = -1
  let inString = false
  let escaped = false

  for (let i = 0; i < raw.length; i += 1) {
    const ch = raw[i]
    if (inString) {
      if (escaped) {
        escaped = false
      } else if (ch === '\\') {
        escaped = true
      } else if (ch === '"') {
        inString = false
      }
      continue
    }
    if (ch === '"') {
      inString = true
      continue
    }
    if (ch === '{') {
      if (depth === 0) start = i
      depth += 1
      continue
    }
    if (ch === '}' && depth > 0) {
      depth -= 1
      if (depth === 0 && start >= 0) {
        const parsed = tryParseJson(raw.slice(start, i + 1))
        if (parsed != null) found.push(parsed)
        start = -1
      }
    }
  }
  return found
}

function unwrapNested(value: unknown): unknown[] {
  if (value == null) return []
  if (isCaseSearchPayload(value)) return [value]

  if (typeof value !== 'object') return []
  const obj = value as Record<string, unknown>
  const out: unknown[] = []

  for (const key of [
    'items',
    'result',
    'output',
    'data',
    'payload',
    'content',
    'tool_output',
    'tool_result',
    'case_cards',
    'response',
  ]) {
    if (!(key in obj)) continue
    const nested = obj[key]
    if (isCaseSearchPayload(nested)) {
      out.push(nested)
      continue
    }
    if (Array.isArray(nested)) {
      for (const item of nested) {
        out.push(...unwrapNested(item))
      }
      continue
    }
    out.push(...unwrapNested(nested))
  }
  return out
}

function pickBestPayload(candidates: AgentCaseSearchPayload[]): AgentCaseSearchPayload | null {
  if (!candidates.length) return null
  return candidates.reduce((best, cur) => (cur.total >= best.total ? cur : best))
}

export function extractCaseSearchFromAgentStream(raw: string): AgentCaseSearchPayload | null {
  const trimmed = (raw || '').trim()
  if (!trimmed) return null

  const fenced = trimmed.match(/```(?:json)?\s*case_cards\s*([\s\S]*?)```/i)
  if (fenced) {
    const parsed = tryParseJson(fenced[1].trim())
    const hits = unwrapNested(parsed).filter(isCaseSearchPayload)
    const best = pickBestPayload(hits)
    if (best) return best
  }

  const candidates: AgentCaseSearchPayload[] = []
  for (const obj of collectJsonObjects(trimmed)) {
    for (const hit of unwrapNested(obj)) {
      if (isCaseSearchPayload(hit)) candidates.push(hit)
    }
  }

  return pickBestPayload(candidates)
}

const SLOT_FIELDS = new Set([
  'reasoning',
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
])

function isSlotPayload(value: unknown): value is Record<string, unknown> {
  if (!value || typeof value !== 'object') return false
  const obj = value as Record<string, unknown>
  if (obj.refused) return false
  if (Array.isArray(obj.items)) return false
  // 广场流式块常带 type:"message"，不能当作 SQL 填槽
  if (obj.type != null && obj.type !== 'standard' && obj.type !== 'nonstandard') return false
  return [...SLOT_FIELDS].some((key) => {
    const v = obj[key]
    return v != null && v !== ''
  })
}

function pickSlots(obj: Record<string, unknown>): Record<string, unknown> {
  const out: Record<string, unknown> = {}
  for (const [key, value] of Object.entries(obj)) {
    if (value == null) continue
    if (SLOT_FIELDS.has(key) || key === 'user_text') out[key] = value
  }
  return out
}

/** 从 Agent 流式响应中提取 SQL 填槽 JSON（供 POST /cases/agent/sql-search）。 */
export function extractAgentSqlSlots(raw: string): Record<string, unknown> | null {
  const trimmed = (raw || '').trim()
  if (!trimmed) return null

  const objects = collectJsonObjects(trimmed)
  for (let i = objects.length - 1; i >= 0; i -= 1) {
    const obj = objects[i]
    if (!obj || typeof obj !== 'object') continue
    const record = obj as Record<string, unknown>
    if (isSlotPayload(record)) return pickSlots(record)

    for (const key of ['arguments', 'input', 'parameters', 'payload', 'data']) {
      const nested = record[key]
      if (nested && typeof nested === 'object' && isSlotPayload(nested)) {
        return pickSlots(nested as Record<string, unknown>)
      }
      if (typeof nested === 'string') {
        const parsed = tryParseJson(nested)
        if (parsed && typeof parsed === 'object' && isSlotPayload(parsed)) {
          return pickSlots(parsed as Record<string, unknown>)
        }
      }
    }
  }
  return null
}
