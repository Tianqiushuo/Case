import { sanitizeCustomerDisplayName } from './caseContent'

const GENERIC_COMPANY_SUFFIX_RE = /^(?:股份)?有限公司$|^股份有限公司$/

export function displayCustomerName(name: string | null | undefined): string {
  const cleaned = sanitizeCustomerDisplayName(name)
  if (!cleaned || GENERIC_COMPANY_SUFFIX_RE.test(cleaned)) return (name || '').trim()
  return cleaned
}
