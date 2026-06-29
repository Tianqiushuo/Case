import { AGENT_API } from '../config/apiPaths'
import { agentSqlSearchCases, mapApiSearchResponse } from './caseApi'
import {
  CASE_AGENT_TEMPLATE_ID,
  clearAgentSession,
  loadAgentCredentials,
  saveAgentCredentials,
  type AgentCredentials,
  type AgentSession,
} from '../config/agentConfig'
import type { SortOption, TypeFilter } from '../types/case'
import {
  extractAgentSqlSlots,
  extractAgentSummary,
  extractCaseSearchFromAgentStream,
  resolveAgentStreamDisplay,
  type AgentStreamDisplayState,
} from '../utils/agentCaseSearch'
import { buildAgentSqlSearchPrompt, normalizeCaseSearchQuery } from '../utils/agentSqlSearchPrompt'
import { collectAgentStreamText } from '../utils/agentStream'
import { formatApiErrorMessage, isInvalidAgentToken } from '../utils/apiError'
import { resolveCaseApiBase } from '../utils/caseApiBase'

const API_BASE = resolveCaseApiBase()
const AGENT_STREAM_TIMEOUT_MS = 120_000

class AgentAuthError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'AgentAuthError'
  }
}

async function throwAgentHttpError(response: Response, fallback: string): Promise<never> {
  const body = await response.text()
  const message = formatApiErrorMessage(response.status, body) || `${fallback}: HTTP ${response.status}`
  if (isInvalidAgentToken(response.status, message) || isInvalidAgentToken(response.status, body)) {
    clearAgentSession()
    throw new AgentAuthError(message)
  }
  throw new Error(message)
}

function isAgentAuthError(err: unknown): err is AgentAuthError {
  return err instanceof AgentAuthError
}

export interface ProvisionResult {
  code: number
  msg?: string
  token?: string
  workspace_id?: number
  session_id?: number
}

function buildChatInput(text: string) {
  return [
    {
      role: 'user',
      type: 'message',
      content: [
        {
          type: 'text',
          text,
          status: 'created',
        },
      ],
    },
  ]
}

async function provisionAgent(userCode: string): Promise<AgentCredentials> {
  const response = await fetch(`${API_BASE}${AGENT_API.provision}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      user_code: userCode,
      template_id: CASE_AGENT_TEMPLATE_ID,
    }),
  })

  if (!response.ok) {
    await throwAgentHttpError(response, 'Agent 接入失败')
  }

  const data = (await response.json()) as ProvisionResult
  if (data.code !== 0 || !data.token || !data.workspace_id) {
    throw new Error(data.msg || `Agent 接入失败 (${data.code ?? 'unknown'})`)
  }

  const session: AgentCredentials = {
    userCode,
    token: data.token,
    workspaceId: data.workspace_id,
  }
  saveAgentCredentials(session)
  return session
}

async function createAgentSession(creds: AgentCredentials): Promise<number> {
  const response = await fetch(`${API_BASE}${AGENT_API.session}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${creds.token}`,
    },
    body: JSON.stringify({ workspace_id: creds.workspaceId }),
  })

  if (!response.ok) {
    await throwAgentHttpError(response, '创建 Agent 会话失败')
  }

  const data = (await response.json()) as { session_id?: number }
  if (!data.session_id) {
    throw new Error('创建 Agent 会话失败：未返回 session_id')
  }
  return data.session_id
}

export async function ensureAgentSession(userCode: string, force = false): Promise<AgentSession> {
  const code = userCode.trim()
  if (!code) throw new Error('未获取到工号，请重新登录')

  let creds = !force ? loadAgentCredentials(code) : null
  if (!creds) {
    creds = await provisionAgent(code)
  }

  try {
    const sessionId = await createAgentSession(creds)
    return { ...creds, sessionId }
  } catch (err) {
    if (isAgentAuthError(err)) {
      creds = await provisionAgent(code)
      const sessionId = await createAgentSession(creds)
      return { ...creds, sessionId }
    }
    throw err
  }
}

export type AgentStreamProgress = AgentStreamDisplayState

async function streamAgentChatRaw(
  session: AgentSession,
  message: string,
  onProgress?: (state: AgentStreamProgress) => void,
  signal?: AbortSignal,
): Promise<string> {
  const text = message.trim()
  if (!text) return ''

  const response = await fetch(`${API_BASE}${AGENT_API.chat}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${session.token}`,
    },
    body: JSON.stringify({
      workspace_id: session.workspaceId,
      session_id: session.sessionId,
      input: buildChatInput(text),
      stream: true,
    }),
    signal,
  })

  if (!response.ok) {
    await throwAgentHttpError(response, 'AI 对话失败')
  }

  if (!response.body) throw new Error('AI 对话无流式响应')

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let rawBuffer = ''
  let timedOut = false
  const timeoutId = window.setTimeout(() => {
    timedOut = true
    void reader.cancel()
  }, AGENT_STREAM_TIMEOUT_MS)

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      rawBuffer += decoder.decode(value, { stream: true })
      if (!onProgress) continue
      const streamText = collectAgentStreamText(rawBuffer)
      onProgress(resolveAgentStreamDisplay(streamText))
    }

    if (onProgress) {
      const streamText = collectAgentStreamText(rawBuffer)
      onProgress(resolveAgentStreamDisplay(streamText))
    }

    return rawBuffer
  } catch (err) {
    if (timedOut) throw new Error('AI 检索超时，请稍后重试')
    throw err
  } finally {
    window.clearTimeout(timeoutId)
  }
}

export type SmartSearchSlotCache = {
  slots: Record<string, unknown>
  reasoning: string
  userText: string
}

export type AgentSmartSearchResult = ReturnType<typeof mapApiSearchResponse> & {
  aiSummary: string | null
  slotCache?: SmartSearchSlotCache | null
}

function resolveSortFromSlots(slots: Record<string, unknown>, fallback: SortOption): SortOption {
  const sortFromSlots = slots.sort
  return sortFromSlots === '按照规模排序' || sortFromSlots === '综合排序'
    ? sortFromSlots
    : fallback
}

function buildSlotCache(slots: Record<string, unknown>, userText: string): SmartSearchSlotCache {
  return {
    slots,
    reasoning: String(slots.reasoning || '广场 Agent 填槽检索'),
    userText,
  }
}

export async function agentSmartSearchCases(params: {
  userCode: string
  query: string
  type: TypeFilter
  sort: SortOption
  page: number
  pageSize: number
  signal?: AbortSignal
  slotCache?: SmartSearchSlotCache | null
  onStreamProgress?: (state: AgentStreamProgress) => void
}): Promise<AgentSmartSearchResult> {
  const userCode = params.userCode.trim()
  if (!userCode) throw new Error('未获取到工号，请重新登录')

  const query = normalizeCaseSearchQuery(params.query)
  if (!query) throw new Error('请输入搜索描述')

  if (params.slotCache) {
    const searchResult = await agentSqlSearchCases({
      userText: params.slotCache.userText || query,
      reasoning: params.slotCache.reasoning,
      type: params.type,
      sort: params.sort,
      page: params.page,
      pageSize: params.pageSize,
      slots: params.slotCache.slots,
    })
    return { ...searchResult, aiSummary: null, slotCache: params.slotCache }
  }

  const agentQuery = buildAgentSqlSearchPrompt({
    query,
    type: params.type,
    sort: params.sort,
    page: params.page,
    pageSize: params.pageSize,
  })

  let session = await ensureAgentSession(userCode)
  let raw = ''
  try {
    raw = await streamAgentChatRaw(session, agentQuery, params.onStreamProgress, params.signal)
  } catch (err) {
    if (isAgentAuthError(err)) {
      session = await ensureAgentSession(userCode, true)
      raw = await streamAgentChatRaw(session, agentQuery, params.onStreamProgress, params.signal)
    } else {
      throw err
    }
  }

  const streamText = collectAgentStreamText(raw)
  const aiSummary = extractAgentSummary(raw) ?? extractAgentSummary(streamText)
  const slots = extractAgentSqlSlots(raw) ?? extractAgentSqlSlots(streamText)

  // Agent Skill 若已在服务端调 sql-search 且返回了案例列表，流中可能直接带 items
  const embedded =
    extractCaseSearchFromAgentStream(streamText) ?? extractCaseSearchFromAgentStream(raw)
  if (embedded && embedded.items.length > 0) {
    const normalized = {
      items: embedded.items as Parameters<typeof mapApiSearchResponse>[0]['items'],
      total: embedded.total,
      page: embedded.page ?? params.page,
      page_size: embedded.page_size ?? params.pageSize,
      page_count:
        embedded.page_count ??
        Math.max(1, Math.ceil(embedded.total / (embedded.page_size ?? params.pageSize))),
      meta: embedded.meta ?? {},
    }
    const slotCache =
      slots && !slots.refused ? buildSlotCache(slots, query) : null
    return { ...mapApiSearchResponse(normalized), aiSummary, slotCache }
  }

  // 标准路径：解析 Agent 填槽 → 前端转发 dw_api sql-search 查库
  if (!slots) {
    throw new Error('AI 未返回可解析的检索条件，请稍后重试')
  }
  if (slots.refused) {
    throw new Error(String(slots.reasoning || 'AI 无法解析该检索条件'))
  }

  const resolvedSort = resolveSortFromSlots(slots, params.sort)

  const searchResult = await agentSqlSearchCases({
    userText: query,
    reasoning: String(slots.reasoning || '广场 Agent 填槽检索'),
    type: params.type,
    sort: resolvedSort,
    page: params.page,
    pageSize: params.pageSize,
    slots,
  })

  return {
    ...searchResult,
    aiSummary,
    slotCache: buildSlotCache(slots, query),
  }
}

export async function streamAgentChat(
  session: AgentSession,
  message: string,
  onText: (text: string) => void,
  signal?: AbortSignal,
): Promise<void> {
  const text = message.trim()
  if (!text) return

  const raw = await streamAgentChatRaw(session, text, onText ? (state) => {
    if (state.summary) onText(state.summary)
    else if (state.thinking) onText(state.thinking)
  } : undefined, signal)
  if (onText && raw && !raw.includes('【总结】')) {
    const { extractTextFromStreamChunk } = await import('../utils/agentStream')
    for (const line of raw.split(/\r?\n/)) {
      const chunk = extractTextFromStreamChunk(line)
      if (chunk) onText(chunk)
    }
  }
}

export async function askAgent(
  userCode: string,
  message: string,
  onText: (text: string) => void,
  signal?: AbortSignal,
): Promise<void> {
  let session = await ensureAgentSession(userCode)
  try {
    await streamAgentChat(session, message, onText, signal)
  } catch (err) {
    if (isAgentAuthError(err)) {
      session = await ensureAgentSession(userCode, true)
      await streamAgentChat(session, message, onText, signal)
      return
    }
    throw err
  }
}
