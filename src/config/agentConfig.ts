/** 案例助手广场直用模板 ID（provision 入参 template_id） */
export const CASE_AGENT_TEMPLATE_ID = Number(
  import.meta.env.VITE_CASE_AGENT_TEMPLATE_ID || '1925',
)

const AGENT_SESSION_KEY = 'case_agent_session_v1'

export interface AgentSession {
  userCode: string
  token: string
  workspaceId: number
  sessionId: number
}

export function loadAgentSession(userCode: string): AgentSession | null {
  try {
    const raw = sessionStorage.getItem(AGENT_SESSION_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as AgentSession
    if (parsed.userCode !== userCode || !parsed.token) return null
    return parsed
  } catch {
    return null
  }
}

export function saveAgentSession(session: AgentSession) {
  sessionStorage.setItem(AGENT_SESSION_KEY, JSON.stringify(session))
}

export function clearAgentSession() {
  sessionStorage.removeItem(AGENT_SESSION_KEY)
}
