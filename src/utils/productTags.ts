import type { CaseItem, ProductAffiliationEntry } from '../types/case'

/** 内部小类「不统计」对用户展示为「其他」（如物联网 SI-EX-KIT-T1 / SI-ME-RP-433） */
export function displayProductMinor(minor: string): string {
  const m = (minor || '').trim()
  if (m === '不统计') return '其他'
  return m
}

function affiliationLabels(entries: ProductAffiliationEntry[] | undefined): string[] {
  if (!entries?.length) return []
  const seen = new Set<string>()
  const labels: string[] = []
  for (const entry of entries) {
    const minor = (entry.minor || '').trim()
    const major = (entry.major || '').trim()
    const label = displayProductMinor(minor) || major
    if (!label || seen.has(label)) continue
    seen.add(label)
    labels.push(label)
  }
  return labels
}

export function formatProductTags(item: CaseItem, limit = 4): string[] {
  const fromAffiliation = affiliationLabels(item.productAffiliation)
  if (fromAffiliation.length) return fromAffiliation.slice(0, limit)
  if (!item.product || item.product === '未标注产品') return []
  return item.product
    .split(/[、,，]/)
    .map((s) => s.trim())
    .filter(Boolean)
    .slice(0, limit)
}
