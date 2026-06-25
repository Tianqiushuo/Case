/**
 * 案例助手 API 路径（与项目基座 filebase 一致：/sf/api/...）
 * 线上示例：https://filebase.sundray.com/sf/api/cases/search
 */
export const CASE_API = {
  search: '/sf/api/cases/search',
  smartSearch: '/sf/api/cases/smart-search',
  agentSearch: '/sf/api/cases/agent/search',
  agentSqlSearch: '/sf/api/cases/agent/sql-search',
  agentSchema: '/sf/api/cases/agent/schema',
  byId: (id: number) => `/sf/api/cases/${id}`,
  attachmentPdf: (id: number, disposition: 'inline' | 'attachment' = 'inline') =>
    `/sf/api/cases/${id}/attachment/pdf?disposition=${disposition}`,
  taxonomyFilters: '/sf/api/cases/taxonomy/filters',
  authConfig: '/sf/api/cases/auth/config',
  authSession: '/sf/api/cases/auth/session',
} as const

/** 广场直用 Agent（基座 Flask 已有 provision / chat 代理，无需升级 Flask 发新接口） */
export const AGENT_API = {
  provision: '/sf/api/agent/provision',
  session: '/sf/api/agent/session',
  chat: '/sf/api/agent/chat',
} as const
