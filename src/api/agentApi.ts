import { AGENT_API } from '../config/apiPaths'
import { mapApiSearchResponse } from './caseApi'
import {
  CASE_AGENT_TEMPLATE_ID,
  clearAgentSession,
  loadAgentSession,
  saveAgentSession,
  type AgentSession,
} from '../config/agentConfig'
import type { SortOption, TypeFilter } from '../types/case'
import { extractCaseSearchFromAgentStream } from '../utils/agentCaseSearch'
import { resolveCaseApiBase } from '../utils/caseApiBase'

const API_BASE = resolveCaseApiBase()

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

async function provisionAgent(userCode: string): Promise<AgentSession> {
  const response = await fetch(`${API_BASE}${AGENT_API.provision}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      user_code: userCode,
      template_id: CASE_AGENT_TEMPLATE_ID,
    }),
  })

  if (!response.ok) {
    const body = await response.text()
    throw new Error(body || `Agent 接入失败: HTTP ${response.status}`)
  }

  const data = (await response.json()) as ProvisionResult
  if (data.code !== 0 || !data.token || !data.workspace_id || !data.session_id) {
    throw new Error(data.msg || `Agent 接入失败 (${data.code ?? 'unknown'})`)
  }

  const session: AgentSession = {
    userCode,
    token: data.token,
    workspaceId: data.workspace_id,
    sessionId: data.session_id,
  }
  saveAgentSession(session)
  return session
}

export async function ensureAgentSession(userCode: string, force = false): Promise<AgentSession> {
  const code = userCode.trim()
  if (!code) throw new Error('未获取到工号，请重新登录')

  if (!force) {
    const cached = loadAgentSession(code)
    if (cached) return cached
  }

  return provisionAgent(code)
}

async function readAgentStreamBuffer(
  session: AgentSession,
  message: string,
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

  if (response.status === 401) {
    clearAgentSession()
    throw new Error('AI 会话已失效，请重试')
  }

  if (!response.ok) {
    const body = await response.text()
    throw new Error(body || `AI 对话失败: HTTP ${response.status}`)
  }

  if (!response.body) throw new Error('AI 对话无流式响应')

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
  }

  return buffer
}

export async function agentSmartSearchCases(params: {
  userCode: string
  query: string
  type: TypeFilter
  sort: SortOption
  page: number
  pageSize: number
  signal?: AbortSignal
}) {
  const userCode = params.userCode.trim()
  if (!userCode) throw new Error('未获取到工号，请重新登录')

  const query = params.query.trim()
  if (!query) throw new Error('请输入搜索描述')

  const pageHint =
    params.page > 1 ? `（第 ${params.page} 页，每页 ${params.pageSize} 条）` : ''
  const agentQuery = `${query}${pageHint}`

  let session = await ensureAgentSession(userCode)
  let raw = ''
  try {
    raw = await readAgentStreamBuffer(session, agentQuery, params.signal)
  } catch (err) {
    if (err instanceof Error && err.message.includes('会话已失效')) {
      session = await ensureAgentSession(userCode, true)
      raw = await readAgentStreamBuffer(session, agentQuery, params.signal)
    } else {
      throw err
    }
  }

  const payload = extractCaseSearchFromAgentStream(raw)
  if (!payload?.items?.length && payload?.total !== 0) {
    throw new Error('AI 未返回可解析的案例列表，请稍后重试')
  }

  const normalized = {
    items: payload.items as Parameters<typeof mapApiSearchResponse>[0]['items'],
    total: payload.total,
    page: payload.page ?? params.page,
    page_size: payload.page_size ?? params.pageSize,
    page_count:
      payload.page_count ??
      Math.max(1, Math.ceil(payload.total / (payload.page_size ?? params.pageSize))),
    meta: payload.meta ?? {},
  }

  return mapApiSearchResponse(normalized)
}

export async function streamAgentChat(
  session: AgentSession,
  message: string,
  onText: (text: string) => void,
  signal?: AbortSignal,
): Promise<void> {
  const text = message.trim()
  if (!text) return

  const raw = await readAgentStreamBuffer(session, text, signal)
  if (onText && raw) {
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
    if (err instanceof Error && err.message.includes('会话已失效')) {
      session = await ensureAgentSession(userCode, true)
      await streamAgentChat(session, message, onText, signal)
      return
    }
    throw err
  }
}
