/**
 * 案例 API 基地址
 *
 * - 开发 (import.meta.env.DEV)：留空 → 相对路径，走 Vite /sf/ → Flask → dw_api
 * - 生产同源 (VITE_CASE_API_SAME_ORIGIN=true)：留空 → 相对路径 /sf/api/cases（经基座 Flask 代理）
 * - 显式配置 VITE_CASE_API_BASE_URL：直连独立 API 域名
 * - 否则回退 VITE_API_BASE_URL（中间件同源，旧集成方式）
 */
export function resolveCaseApiBase(): string {
  const explicit = String(import.meta.env.VITE_CASE_API_BASE_URL ?? '').trim()
  if (explicit) {
    return explicit.replace(/\/$/, '')
  }

  if (import.meta.env.DEV || import.meta.env.VITE_CASE_API_SAME_ORIGIN === 'true') {
    return ''
  }

  const shared = String(import.meta.env.VITE_API_BASE_URL || '').trim()
  return shared.replace(/\/$/, '')
}
