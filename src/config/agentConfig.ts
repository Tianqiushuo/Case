/** 案例助手广场直用模板 ID（provision 入参 template_id） */
export const CASE_AGENT_TEMPLATE_ID = Number(
  import.meta.env.VITE_CASE_AGENT_TEMPLATE_ID || '92',
)

const AGENT_CREDS_KEY = 'case_agent_credentials_v1'
const LEGACY_SESSION_KEY = 'case_agent_session_v1'

/** 可复用的广场凭证（token + 工作区）；每次智能搜索再单独建 session */
export interface AgentCredentials {
  userCode: string
  token: string
  workspaceId: number
}

/** 单次对话会话（含 session_id，每次智能搜索新建） */
export interface AgentSession extends AgentCredentials {
  sessionId: number
}

export function loadAgentCredentials(userCode: string): AgentCredentials | null {
  try {
    const raw = sessionStorage.getItem(AGENT_CREDS_KEY)
    if (raw) {
      const parsed = JSON.parse(raw) as AgentCredentials
      if (parsed.userCode === userCode && parsed.token && parsed.workspaceId) return parsed
    }

    const legacy = sessionStorage.getItem(LEGACY_SESSION_KEY)
    if (legacy) {
      const parsed = JSON.parse(legacy) as AgentSession
      if (parsed.userCode === userCode && parsed.token && parsed.workspaceId) {
        const creds: AgentCredentials = {
          userCode: parsed.userCode,
          token: parsed.token,
          workspaceId: parsed.workspaceId,
        }
        saveAgentCredentials(creds)
        sessionStorage.removeItem(LEGACY_SESSION_KEY)
        return creds
      }
    }
  } catch {
    // ignore corrupt storage
  }
  return null
}

export function saveAgentCredentials(creds: AgentCredentials) {
  sessionStorage.setItem(AGENT_CREDS_KEY, JSON.stringify(creds))
}

export function clearAgentSession() {
  sessionStorage.removeItem(AGENT_CREDS_KEY)
  sessionStorage.removeItem(LEGACY_SESSION_KEY)
}
