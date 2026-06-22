const STORAGE_KEY = 'dw_case_auth_token'

export function getCaseAuthToken(): string | null {
  if (typeof sessionStorage === 'undefined') return null
  const token = sessionStorage.getItem(STORAGE_KEY)
  return token?.trim() || null
}

export function setCaseAuthToken(token: string) {
  sessionStorage.setItem(STORAGE_KEY, token.trim())
}

export function clearCaseAuthToken() {
  sessionStorage.removeItem(STORAGE_KEY)
}

/** 从 URL 读取 token，写入 session 并清理地址栏。 */
export function captureTokenFromUrl(): string | null {
  if (typeof window === 'undefined') return null
  const params = new URLSearchParams(window.location.search)
  const token = (params.get('token') || params.get('Token') || '').trim()
  if (!token) return null
  setCaseAuthToken(token)
  params.delete('token')
  params.delete('Token')
  const query = params.toString()
  const next = `${window.location.pathname}${query ? `?${query}` : ''}${window.location.hash}`
  window.history.replaceState({}, '', next)
  return token
}

export function appendCaseAuthQuery(path: string): string {
  const token = getCaseAuthToken()
  if (!token) return path
  const sep = path.includes('?') ? '&' : '?'
  return `${path}${sep}token=${encodeURIComponent(token)}`
}
