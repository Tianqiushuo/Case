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
