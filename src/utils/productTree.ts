import type { TreeNode } from '../types/case'

type AffiliationToken = { major: string; minor: string }

function parseAffiliationToken(item: unknown): AffiliationToken | null {
  if (!item) return null
  if (typeof item === 'object' && item !== null) {
    const record = item as Record<string, unknown>
    if ('label' in record && typeof record.label === 'string') {
      return null
    }
    const major = String(record.major ?? '').trim()
    const minor = String(record.minor ?? major).trim()
    if (major) return { major, minor }
    return null
  }
  if (typeof item !== 'string') return null
  const text = item.trim()
  if (!text) return null
  if (text.startsWith('{') && text.includes('major')) {
    try {
      const parsed = JSON.parse(text.replace(/'/g, '"')) as Record<string, string>
      const major = String(parsed.major ?? '').trim()
      const minor = String(parsed.minor ?? major).trim()
      if (major) return { major, minor }
    } catch {
      const major = text.match(/['"]major['"]\s*:\s*['"]([^'"]+)['"]/)?.[1]?.trim()
      const minor = text.match(/['"]minor['"]\s*:\s*['"]([^'"]+)['"]/)?.[1]?.trim()
      if (major) return { major, minor: minor || major }
    }
  }
  return null
}

function isTreeNode(item: unknown): item is TreeNode {
  return Boolean(item && typeof item === 'object' && 'label' in item && typeof (item as TreeNode).label === 'string')
}

/** 统一产品树：兼容 TreeNode、{major,minor}、字符串化 dict */
export function normalizeProductTree(items: Array<TreeNode | string | Record<string, unknown>>): TreeNode[] {
  const majorMap = new Map<string, Set<string>>()

  const addPair = (major: string, minor: string) => {
    if (!major) return
    const minors = majorMap.get(major) ?? new Set<string>()
    if (minor) minors.add(minor)
    majorMap.set(major, minors)
  }

  for (const item of items) {
    const token = parseAffiliationToken(item)
    if (token) {
      addPair(token.major, token.minor)
      continue
    }
    if (isTreeNode(item)) {
      const minors = majorMap.get(item.label) ?? new Set<string>()
      for (const child of item.children) {
        const childToken = parseAffiliationToken(child)
        if (childToken) addPair(item.label, childToken.minor)
        else if (typeof child === 'string') minors.add(child)
        else if (isTreeNode(child)) minors.add(child.label)
      }
      majorMap.set(item.label, minors)
    } else if (typeof item === 'string' && !item.startsWith('{')) {
      addPair(item, item)
    }
  }

  return [...majorMap.entries()]
    .sort(([a], [b]) => a.localeCompare(b, 'zh-CN'))
    .map(([label, minors]) => ({
      label,
      children: [...minors]
        .filter((child) => !(label === '物联网' && child === '不统计'))
        .sort((a, b) => a.localeCompare(b, 'zh-CN')),
    }))
}

export function productMajorOptions(tree: TreeNode[]): string[] {
  return tree.map((node) => node.label)
}

/** 已选产品大类时，小类树仅保留对应大类节点 */
export function filterProductTreeByMajors(tree: TreeNode[], selectedMajors: string[]): TreeNode[] {
  if (!selectedMajors.length) return tree
  const majorSet = new Set(selectedMajors)
  return tree.filter((node) => majorSet.has(node.label))
}
