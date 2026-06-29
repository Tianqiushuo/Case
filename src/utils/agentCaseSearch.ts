import { collectAgentStreamText } from './agentStream'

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

/** 从可能含未转义引号的 Agent 输出中，宽松提取填槽字段 */
function parseLooseSlotObject(blob: string): Record<string, unknown> | null {
  const out: Record<string, unknown> = {}

  const simpleField = (key: string) => {
    const m = blob.match(new RegExp(`"${key}"\\s*:\\s*"([^"\\n\\r]+)"`))
    return m?.[1]?.trim()
  }

  for (const key of [
    'product_filter',
    'province_core',
    'city_like',
    'industry_like',
    'solution_like',
    'requirements_like',
    'scale_bucket',
    'prestige_l2',
    'prestige_domain',
    'customer_like',
    'keyword',
  ]) {
    const v = simpleField(key)
    if (v) out[key] = v
  }

  const deviceMin = blob.match(/"device_min"\s*:\s*(\d+)/)
  if (deviceMin) out.device_min = Number(deviceMin[1])

  const deviceMax = blob.match(/"device_max"\s*:\s*(\d+)/)
  if (deviceMax) out.device_max = Number(deviceMax[1])

  const majorIn = blob.match(/"industry_major_in"\s*:\s*(\[[^\]]*\])/)
  if (majorIn) {
    const parsed = tryParseJson(majorIn[1])
    if (Array.isArray(parsed) && parsed.length) out.industry_major_in = parsed
  } else {
    const majorInStr = blob.match(/"industry_major_in"\s*:\s*"([^"\n\r]+)"/)
    if (majorInStr?.[1]) {
      const normalized = normalizeIndustryMajorIn(majorInStr[1])
      if (normalized) out.industry_major_in = normalized
    }
  }

  const refused = /"refused"\s*:\s*true/i.test(blob)
  if (refused) {
    const reason = blob.match(/"reasoning"\s*:\s*"(.+?)"\s*[,}]/s)?.[1]
    return { refused: true, reasoning: reason?.replace(/"/g, '') || '无法检索' }
  }

  const reasoningBeforeField = blob.match(
    /"reasoning"\s*:\s*"((?:\\.|[^"\\])*)"\s*,\s*"(?:product_filter|province_core|keyword|industry_like|industry_major_in|customer_like|solution_like|requirements_like|device_min|scale_bucket|prestige_l2)"/s,
  )
  if (reasoningBeforeField) {
    out.reasoning = reasoningBeforeField[1].replace(/"/g, '')
  } else {
    const r = simpleField('reasoning')
    if (r) out.reasoning = r
  }

  if (!Object.keys(out).length) return null
  if (!out.reasoning) out.reasoning = 'Agent 填槽检索'
  return out
}

function collectJsonObjectStrings(raw: string): string[] {
  const found: string[] = []
  let depth = 0
  let start = -1
  let inString = false
  let escaped = false

  for (let i = 0; i < raw.length; i += 1) {
    const ch = raw[i]
    if (inString) {
      if (escaped) escaped = false
      else if (ch === '\\') escaped = true
      else if (ch === '"') inString = false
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
        found.push(raw.slice(start, i + 1))
        start = -1
      }
    }
  }
  return found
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

const EDUCATION_MAJOR_ALIASES = new Set(['教育', '教育行业', '学校', '校园'])

export function normalizeIndustryMajorIn(value: unknown): string[] | undefined {
  const expandMajor = (text: string): string[] => {
    const label = text.trim()
    if (!label) return []
    if (EDUCATION_MAJOR_ALIASES.has(label) || label.endsWith('教育')) return ['普教', '高教']
    return [label]
  }

  if (value == null || value === '') return undefined
  if (typeof value === 'string') {
    const list = expandMajor(value)
    return list.length ? list : undefined
  }
  if (Array.isArray(value)) {
    const merged: string[] = []
    for (const item of value) {
      if (item == null) continue
      for (const major of expandMajor(String(item))) {
        if (!merged.includes(major)) merged.push(major)
      }
    }
    return merged.length ? merged : undefined
  }
  return undefined
}

function normalizeSlotValue(key: string, value: unknown): unknown {
  if (key === 'industry_major_in') return normalizeIndustryMajorIn(value) ?? value
  return value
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
  if (obj.refused) return true
  if (Array.isArray(obj.items) && typeof obj.total === 'number') return false
  if (obj.type === 'message' || obj.type === 'tool_use' || obj.type === 'tool_result') return false
  if ('summary' in obj || 'aiSummary' in obj || 'chunks' in obj) return false
  return [...SLOT_FIELDS].some((key) => {
    const v = obj[key]
    return v != null && v !== ''
  })
}

function walkNestedSlots(value: unknown): Record<string, unknown> | null {
  if (value == null) return null
  if (typeof value === 'string') {
    if (!value.includes('{')) return null
    return extractAgentSqlSlotsFromText(value)
  }
  if (Array.isArray(value)) {
    for (let i = value.length - 1; i >= 0; i -= 1) {
      const hit = walkNestedSlots(value[i])
      if (hit) return hit
    }
    return null
  }
  if (typeof value !== 'object') return null

  const record = value as Record<string, unknown>
  if (isSlotPayload(record)) return pickSlots(record)

  for (const key of [
    'arguments',
    'input',
    'parameters',
    'payload',
    'data',
    'text',
    'content',
    'message',
    'output',
    'result',
    'tool_output',
    'tool_result',
  ]) {
    const hit = walkNestedSlots(record[key])
    if (hit) return hit
  }
  return null
}

function pickSlots(obj: Record<string, unknown>): Record<string, unknown> {
  const out: Record<string, unknown> = {}
  for (const [key, value] of Object.entries(obj)) {
    if (value == null) continue
    if (!SLOT_FIELDS.has(key) && key !== 'user_text') continue
    const normalized = normalizeSlotValue(key, value)
    if (normalized == null || normalized === '') continue
    if (Array.isArray(normalized) && normalized.length === 0) continue
    out[key] = normalized
  }
  if (obj.sort === '综合排序' || obj.sort === '按照规模排序') out.sort = obj.sort
  return out
}

function extractAgentSqlSlotsFromText(text: string): Record<string, unknown> | null {
  const fillSection = sliceFillSlotSection(text)
  const trimmed = (fillSection ?? text).trim().replace(/【填槽】\s*/gi, '').trim()
  if (!trimmed) return null

  const fencedMatches = [...trimmed.matchAll(/```(?:json)?\s*([\s\S]*?)```/gi)]
  for (let i = fencedMatches.length - 1; i >= 0; i -= 1) {
    const block = fencedMatches[i][1].trim()
    const parsed = tryParseJson(block)
    if (parsed && typeof parsed === 'object' && isSlotPayload(parsed)) {
      return pickSlots(parsed as Record<string, unknown>)
    }
    const loose = parseLooseSlotObject(block)
    if (loose && isSlotPayload(loose)) return pickSlots(loose)
  }

  const objectStrings = collectJsonObjectStrings(trimmed)
  for (let i = objectStrings.length - 1; i >= 0; i -= 1) {
    const blob = objectStrings[i]
    const parsed = tryParseJson(blob)
    if (parsed && typeof parsed === 'object' && isSlotPayload(parsed)) {
      return pickSlots(parsed as Record<string, unknown>)
    }
    const loose = parseLooseSlotObject(blob)
    if (loose && isSlotPayload(loose)) return pickSlots(loose)
  }

  const objects = collectJsonObjects(trimmed)
  for (let i = objects.length - 1; i >= 0; i -= 1) {
    const hit = walkNestedSlots(objects[i])
    if (hit) return hit
  }

  const lastBrace = trimmed.lastIndexOf('{')
  if (lastBrace >= 0) {
    const tail = trimmed.slice(lastBrace)
    const loose = parseLooseSlotObject(tail)
    if (loose && isSlotPayload(loose)) return pickSlots(loose)
  }

  return null
}

function sliceSummarySection(text: string): string | null {
  const trimmed = (text || '').trim()
  const beforeFill = trimmed.match(/【总结】\s*([\s\S]*?)(?=【填槽】)/i)
  if (beforeFill) return beforeFill[1].trim()

  const afterFill = trimmed.match(/【填槽】[\s\S]*?\}\s*【总结】\s*([\s\S]*?)$/i)
  if (afterFill) return afterFill[1].trim()

  return null
}

/** 仅取【填槽】段，避免总结正文或 KB 分片里的 JSON 被误识别为填槽 */
function sliceFillSlotSection(text: string): string | null {
  const m = (text || '').match(/【填槽】\s*([\s\S]*)/i)
  return m?.[1]?.trim() || null
}

function cleanAgentSummaryText(text: string): string {
  return (text || '')
    .replace(/```[\s\S]*?```/g, '')
    .replace(/^\s*【总结】\s*/i, '')
    .replace(/^\s*【AI总结】\s*/i, '')
    .replace(/【填槽】[\s\S]*$/i, '')
    .replace(/\{[\s\S]*\}$/s, '')
    .replace(/\\n/g, '\n')
    .replace(/[（(]\s*仅纯中文[\s\S]*?[）)]/gi, '')
    .replace(/再输出\s*[:：]\s*/gi, '')
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line && !looksLikePromptInstructionLeak(line))
    .join(' ')
    .trim()
}

const SUMMARY_INSTRUCTION_LEAK =
  /\b(i must not|i should state|must not fabricate|fabricate content|common sense|intent inference|no relevant|chunks? (were|was) not found|case documents were found)\b/i

const PROMPT_INSTRUCTION_LEAK = [
  /纯中文\s*2[～~\-]4\s*句/i,
  /勿用\s*markdown/i,
  /勿含\s*[\{｛]/i,
  /再输出\s*[:：]/i,
  /首字符\s*[\{｛]/i,
  /末字符\s*[\}｝]/i,
  /勿输出英文/i,
  /【输出格式/i,
  /【填槽字段/i,
  /【本轮：客户案例智能搜索/i,
  /case_query_ai_search/i,
  /勿用\s*markdown\s*代码块/i,
]

function looksLikePromptInstructionLeak(text: string): boolean {
  const t = (text || '').trim()
  if (!t) return true
  for (const pattern of PROMPT_INSTRUCTION_LEAK) {
    if (pattern.test(t)) return true
  }
  if (/^[（(][^）)]*(仅|勿|禁止|勿用|勿含)[^）)]*[）)]$/u.test(t)) return true
  if (/^[:：\s\\n（()）\-—]+$/u.test(t)) return true
  return false
}

function looksLikeAgentInstructionLeak(text: string): boolean {
  const t = (text || '').trim()
  if (!t) return true
  if (looksLikePromptInstructionLeak(t)) return true
  if (SUMMARY_INSTRUCTION_LEAK.test(t)) return true
  if (/^:\s/.test(t) || /\n-\s*For\s*$/i.test(t)) return true

  const cjk = (t.match(/[\u4e00-\u9fff]/g) || []).length
  const latin = (t.match(/[a-zA-Z]/g) || []).length
  if (cjk === 0 && latin >= 8) return true
  if (latin >= 24 && cjk < 6) return true
  if (cjk > 0 && cjk < 12 && /[（(].*勿.*[）)]/.test(t)) return true
  return false
}

function pickChineseSummaryLines(text: string): string | null {
  const lines = (text || '')
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
  const chinese = lines.filter((line) => {
    const cjk = (line.match(/[\u4e00-\u9fff]/g) || []).length
    return cjk >= 4 && !looksLikeAgentInstructionLeak(line)
  })
  if (!chinese.length) return null
  return chinese.join(' ')
}

function isValidAgentSummary(text: string): boolean {
  const summary = cleanAgentSummaryText(text)
  if (summary.length < 12 || summary.startsWith('{')) return false
  if (looksLikeAgentInstructionLeak(summary)) return false
  if (!/[\u4e00-\u9fff]/.test(summary)) return false
  const cjk = (summary.match(/[\u4e00-\u9fff]/g) || []).length
  if (cjk < 8) return false
  return true
}

export function isUsableAgentSummary(text: string | null | undefined): boolean {
  if (!text?.trim()) return false
  return isValidAgentSummary(text)
}

function extractAgentSummaryFromText(text: string): string | null {
  const section = sliceSummarySection(text)
  if (!section) {
    const partial = text.match(/【总结】\s*([\s\S]*)$/i)
    if (!partial) return null
    const summary = cleanAgentSummaryText(partial[1])
    if (isValidAgentSummary(summary)) return summary
    return null
  }

  const chineseOnly = pickChineseSummaryLines(section)
  if (chineseOnly && isValidAgentSummary(chineseOnly)) return chineseOnly
  const summary = cleanAgentSummaryText(section)
  if (isValidAgentSummary(summary)) return summary
  return null
}

export type AgentStreamDisplayPhase = 'thinking' | 'summary' | 'slots'

export interface AgentStreamDisplayState {
  phase: AgentStreamDisplayPhase
  thinking: string
  summary: string | null
}

function cleanThinkingText(text: string): string {
  return (text || '')
    .replace(/```[\s\S]*?```/g, '')
    .replace(/^\s*【总结】[\s\S]*$/i, '')
    .trim()
    .slice(0, 4000)
}

const THINKING_STATUS_CN = '正在分析检索意图并匹配案例知识库…'
const SLOTS_STATUS_CN = '正在解析检索条件并查询案例库…'

/** 思考过程多为英文推理，界面展示简短中文状态，避免像卡死。 */
function formatThinkingForDisplay(text: string): string {
  const cleaned = cleanThinkingText(text)
  if (!cleaned) return THINKING_STATUS_CN
  if (!/[\u4e00-\u9fff]/.test(cleaned) && cleaned.length > 20) {
    return THINKING_STATUS_CN
  }
  return cleaned
}

/** 流式展示用：【总结】段内已有中文即展示，须通过总结有效性校验。 */
function extractStreamingSummary(text: string): string | null {
  const section = sliceSummarySection(text)
  const raw = section ?? text.match(/【总结】\s*([\s\S]*)$/i)?.[1]
  if (!raw) return null
  const chineseOnly = pickChineseSummaryLines(raw)
  if (chineseOnly && isValidAgentSummary(chineseOnly)) return chineseOnly
  const summary = cleanAgentSummaryText(raw)
  if (isValidAgentSummary(summary)) return summary
  return null
}

/** 根据当前累积流文本，决定展示 thinking 还是正式【总结】。 */
export function resolveAgentStreamDisplay(text: string): AgentStreamDisplayState {
  const streamText = (text || '').trim()
  if (!streamText) return { phase: 'thinking', thinking: '', summary: null }

  const summaryMarker = streamText.search(/【总结】/i)
  if (summaryMarker >= 0) {
    const streamingSummary = extractStreamingSummary(streamText)
    const finalSummary = extractAgentSummaryFromText(streamText)
    const summary = finalSummary || streamingSummary
    if (summary) {
      return { phase: 'summary', thinking: '', summary }
    }
    return {
      phase: 'thinking',
      thinking: formatThinkingForDisplay(streamText.slice(0, summaryMarker)),
      summary: null,
    }
  }

  const fillMarker = streamText.search(/【填槽】/i)
  if (fillMarker >= 0) {
    return {
      phase: 'slots',
      thinking: SLOTS_STATUS_CN,
      summary: null,
    }
  }
  return {
    phase: 'thinking',
    thinking: formatThinkingForDisplay(streamText),
    summary: null,
  }
}

/** 从 Agent 流式响应中提取【总结】（由 Agent 检索案例知识库后生成）。 */
export function extractAgentSummary(raw: string): string | null {
  const trimmed = (raw || '').trim()
  if (!trimmed) return null

  const streamText = collectAgentStreamText(trimmed)
  const sources =
    streamText && streamText !== trimmed ? [streamText, trimmed] : [trimmed]

  for (const source of sources) {
    const summary = extractAgentSummaryFromText(source)
    if (summary) return summary
  }
  return null
}

/** 从 Agent 流式响应中提取 SQL 填槽 JSON（供 POST /cases/agent/sql-search）。 */
export function extractAgentSqlSlots(raw: string): Record<string, unknown> | null {
  const trimmed = (raw || '').trim()
  if (!trimmed) return null

  const streamText = collectAgentStreamText(trimmed)
  const sources = streamText && streamText !== trimmed ? [streamText, trimmed] : [trimmed]

  for (const source of sources) {
    const slots = extractAgentSqlSlotsFromText(source)
    if (slots) return slots
  }
  return null
}
