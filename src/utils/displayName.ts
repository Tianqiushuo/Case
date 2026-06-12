import { extractCustomerNameFromIntro, sanitizeCustomerDisplayName } from './caseContent'

const GENERIC_COMPANY_SUFFIX_RE = /^(?:股份)?有限公司$|^股份有限公司$/

export function displayCustomerName(
  name: string | null | undefined,
  introText?: string | null,
): string {
  const raw = (name || '').trim()
  const cleaned = sanitizeCustomerDisplayName(raw)
  if (cleaned && !GENERIC_COMPANY_SUFFIX_RE.test(cleaned)) return cleaned
  if (raw && !GENERIC_COMPANY_SUFFIX_RE.test(raw)) return raw
  const fromIntro = extractCustomerNameFromIntro(introText)
  if (fromIntro) return fromIntro
  return ''
}
