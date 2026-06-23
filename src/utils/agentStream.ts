function collectText(value: unknown): string {
  if (value == null) return ''
  if (typeof value === 'string') return value
  if (Array.isArray(value)) return value.map(collectText).join('')
  if (typeof value !== 'object') return ''

  const obj = value as Record<string, unknown>
  let out = ''

  if (typeof obj.text === 'string') out += obj.text
  if (typeof obj.delta === 'string') out += obj.delta
  if (typeof obj.content === 'string') out += obj.content

  if (Array.isArray(obj.content)) {
    for (const item of obj.content) {
      out += collectText(item)
    }
  }

  for (const key of ['message', 'output', 'data', 'event', 'payload', 'result']) {
    if (key in obj) out += collectText(obj[key])
  }

  return out
}

export function extractTextFromStreamChunk(line: string): string {
  const trimmed = line.trim()
  if (!trimmed || trimmed === '[DONE]') return ''

  const payload = trimmed.startsWith('data:') ? trimmed.slice(5).trim() : trimmed
  if (!payload || payload === '[DONE]') return ''

  try {
    return collectText(JSON.parse(payload))
  } catch {
    return ''
  }
}
