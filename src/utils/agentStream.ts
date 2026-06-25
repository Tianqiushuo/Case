function collectText(value: unknown): string {
  if (value == null) return ''
  if (typeof value === 'string') return value
  if (Array.isArray(value)) return value.map(collectText).join('')
  if (typeof value !== 'object') return ''

  const obj = value as Record<string, unknown>
  let out = ''

  if (typeof obj.text === 'string') out += obj.text
  if (typeof obj.delta === 'string') out += obj.delta
  else if (obj.delta != null) out += collectText(obj.delta)
  if (typeof obj.content === 'string') out += obj.content
  if (typeof obj.output_text === 'string') out += obj.output_text
  if (typeof obj.value === 'string') out += obj.value

  if (Array.isArray(obj.content)) {
    for (const item of obj.content) {
      out += collectText(item)
    }
  }

  for (const key of ['message', 'output', 'data', 'event', 'payload', 'result', 'choices']) {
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

/** 将广场 Agent 流式响应拼接为纯文本（填槽 JSON 常在 content.text 中）。 */
export function collectAgentStreamText(raw: string): string {
  const trimmed = (raw || '').trim()
  if (!trimmed) return ''

  const fromLines = trimmed
    .split(/\r?\n/)
    .map((line) => extractTextFromStreamChunk(line))
    .join('')

  const fromLinesTrimmed = fromLines.trim()
  if (fromLinesTrimmed) return fromLinesTrimmed

  try {
    const whole = collectText(JSON.parse(trimmed)).trim()
    if (whole) return whole
  } catch {
    // not a single JSON envelope
  }

  return trimmed
}
