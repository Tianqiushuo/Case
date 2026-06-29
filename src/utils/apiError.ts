function extractNestedApiMessage(detail: string): string | null {
  const start = detail.indexOf('{')
  if (start < 0) return null
  const candidates = [detail.slice(start), detail.match(/\{[\s\S]*\}$/)?.[0]].filter(Boolean) as string[]
  for (const candidate of candidates) {
    try {
      const inner = JSON.parse(candidate) as { message?: string; msg?: string }
      if (inner.message) return inner.message
      if (inner.msg) return inner.msg
    } catch {
      // try next candidate
    }
  }
  return null
}

export function formatApiErrorMessage(status: number, text: string): string {
  const body = text.trim()
  if (!body) return `请求失败（${status}）`
  if (body.startsWith('<!') || body.includes('<html')) {
    return `服务异常（${status}），请稍后重试`
  }

  try {
    const json = JSON.parse(body) as {
      detail?: string | { message?: string }
      message?: string
      msg?: string
      hint?: string
      dw_case_api_base?: string
    }

    if (typeof json.message === 'string' && json.message) return json.message
    if (typeof json.msg === 'string' && json.msg) return json.msg

    if (status === 502) {
      const detail =
        typeof json.detail === 'string'
          ? json.detail
          : json.detail && typeof json.detail === 'object' && json.detail.message
            ? json.detail.message
            : ''
      const base = json.dw_case_api_base ? `（转发目标 ${json.dw_case_api_base}）` : ''
      if (detail.includes('案例 API 不可用') || detail.includes('Connection refused')) {
        return `案例 API 后端不可达（502）${base}：请确认 dw-case-api 流水线已部署，且 Flask 环境变量 DW_CASE_API_BASE 指向集群 Service`
      }
      return detail
        ? `案例 API 后端异常（502）${base}：${detail}`
        : `案例 API 后端异常（502）${base}：请确认 dw-case-api 已部署且 DW_CASE_API_BASE 已配置`
    }

    if (typeof json.detail === 'string' && json.detail) {
      const nested = extractNestedApiMessage(json.detail)
      if (nested) return nested
      if (json.detail.includes('无效的访问令牌') || json.detail.includes('无效访问令牌')) {
        return '无效的访问令牌'
      }
      if (json.detail.includes('创建会话失败') || json.detail.includes('创建 Agent 会话失败')) {
        return 'AI 会话创建失败，请稍后重试'
      }
      return json.detail
    }

    if (json.detail && typeof json.detail === 'object' && json.detail.message) {
      return json.detail.message
    }
  } catch {
    // not json — fall through
  }

  return body
}

export function isInvalidAgentToken(status: number, message: string): boolean {
  if (status === 401) return true
  const text = message.trim()
  return (
    text.includes('40100') ||
    text.includes('无效的访问令牌') ||
    text.includes('无效访问令牌') ||
    text.includes('会话已失效') ||
    /invalid.*token/i.test(text)
  )
}
