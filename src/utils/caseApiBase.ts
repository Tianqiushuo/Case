/** 案例 API 基地址：集成大项目时与中间件共用 VITE_API_BASE_URL，留空走同源 /sf/api 代理 */
export function resolveCaseApiBase(): string {
  const caseBase = import.meta.env.VITE_CASE_API_BASE_URL
  if (caseBase !== undefined && String(caseBase).trim() !== '') {
    return String(caseBase).trim().replace(/\/$/, '')
  }
  const shared = (import.meta.env.VITE_API_BASE_URL || '').trim()
  return shared.replace(/\/$/, '')
}
