/** AIT 文案：日期 YYYY-MM-DD，日期时间 YYYY-MM-DD HH:mm */
export function formatProjectDate(value: string | undefined | null): string {
  const raw = (value || '').trim()
  if (!raw) return ''
  const datePart = raw.slice(0, 10)
  if (/^\d{4}-\d{2}-\d{2}$/.test(datePart)) return datePart
  return raw
}

export function formatProjectDateTime(value: string | undefined | null): string {
  const raw = (value || '').trim()
  if (!raw) return ''
  if (raw.length >= 16 && /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}/.test(raw)) {
    return raw.slice(0, 16)
  }
  return formatProjectDate(raw)
}
