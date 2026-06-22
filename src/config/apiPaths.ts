/**
 * 案例助手 API 路径（与项目基座 filebase 一致：/sf/api/...）
 * 线上示例：https://filebase.sundray.com/sf/api/cases/search
 */
export const CASE_API = {
  search: '/sf/api/cases/search',
  agentSearch: '/sf/api/cases/agent/search',
  agentSchema: '/sf/api/cases/agent/schema',
  byId: (id: number) => `/sf/api/cases/${id}`,
  attachmentPdf: (id: number, disposition: 'inline' | 'attachment' = 'inline') =>
    `/sf/api/cases/${id}/attachment/pdf?disposition=${disposition}`,
  taxonomyFilters: '/sf/api/cases/taxonomy/filters',
  authConfig: '/sf/api/cases/auth/config',
  authSession: '/sf/api/cases/auth/session',
} as const
