/** 案例 API 基地址：集成大项目时留空走同源/代理，独立开发默认 8001 */
export function resolveCaseApiBase(): string {
  const caseBase = import.meta.env.VITE_CASE_API_BASE_URL
  if (caseBase !== undefined) {
    return caseBase
  }
  return 'http://127.0.0.1:8001'
}
