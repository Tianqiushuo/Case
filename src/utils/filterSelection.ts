import type { FilterGroup, TreeNode } from '../types/case'

export function hierarchyChildKey(parent: string, child: string): string {
  return `${parent}/${child}`
}

export function parseHierarchyChildKey(value: string): { parent: string; child: string } | null {
  const idx = value.indexOf('/')
  if (idx <= 0) return null
  return { parent: value.slice(0, idx), child: value.slice(idx + 1) }
}

export function treeToParentChildMap(nodes: TreeNode[]): Map<string, string[]> {
  const map = new Map<string, string[]>()
  for (const node of nodes) {
    map.set(
      node.label,
      node.children.map((child) => (typeof child === 'string' ? child : child.label)),
    )
  }
  return map
}

export function areaToParentChildMap(area: Record<string, string[]>): Map<string, string[]> {
  return new Map(Object.entries(area))
}

export function normalizeHierarchySelection(
  selected: Iterable<string>,
  childMap: Map<string, string[]>,
): Set<string> {
  const minorsByLabel = new Map<string, string[]>()
  for (const [parent, children] of childMap) {
    for (const child of children) {
      const owners = minorsByLabel.get(child) ?? []
      owners.push(parent)
      minorsByLabel.set(child, owners)
    }
  }

  const next = new Set<string>()
  for (const value of selected) {
    if (parseHierarchyChildKey(value)) {
      next.add(value)
      continue
    }
    if (childMap.has(value)) {
      next.add(value)
      continue
    }
    const owners = minorsByLabel.get(value) ?? []
    if (owners.length === 1) {
      next.add(hierarchyChildKey(owners[0], value))
      continue
    }
    if (owners.length > 1) continue
    next.add(value)
  }
  return next
}

export function isParentFullySelected(
  parent: string,
  childMap: Map<string, string[]>,
  selected: Set<string>,
): boolean {
  const children = childMap.get(parent) ?? []
  if (!children.length) return selected.has(parent)
  return (
    selected.has(parent) ||
    children.every((child) => selected.has(hierarchyChildKey(parent, child)))
  )
}

/** 选中框仅展示上级：子级全选时折叠为父级名称 */
export function collapseHierarchyLabels(
  selected: Set<string>,
  childMap: Map<string, string[]>,
): string[] {
  const labels: string[] = []
  const covered = new Set<string>()

  for (const [parent, children] of childMap) {
    if (isParentFullySelected(parent, childMap, selected)) {
      labels.push(parent)
      children.forEach((child) => covered.add(hierarchyChildKey(parent, child)))
      covered.add(parent)
    }
  }

  for (const value of selected) {
    if (covered.has(value)) continue
    const parsed = parseHierarchyChildKey(value)
    if (parsed) labels.push(`${parsed.parent}/${parsed.child}`)
    else labels.push(value)
  }
  return labels
}

/** 将内部复合选中键转为 API 可识别的行业/产品 token（大类名） */
export function hierarchySelectionToApiTokens(
  selected: Set<string>,
  childMap: Map<string, string[]>,
): string[] {
  const tokens: string[] = []
  const consumed = new Set<string>()

  for (const [parent, children] of childMap) {
    if (!isParentFullySelected(parent, childMap, selected)) continue
    tokens.push(parent)
    consumed.add(parent)
    children.forEach((child) => consumed.add(hierarchyChildKey(parent, child)))
  }

  for (const value of selected) {
    if (consumed.has(value)) continue
    const parsed = parseHierarchyChildKey(value)
    if (parsed) {
      tokens.push(parsed.parent)
      consumed.add(value)
      continue
    }
    if (!childMap.has(value)) tokens.push(value)
  }

  return [...new Set(tokens)]
}

/** 级联主列勾选：仅反映大类键是否在选中集中。 */
export function isPrimaryHierarchyChecked(
  parent: string,
  _childMap: Map<string, string[]>,
  selected: Set<string>,
): boolean {
  return selected.has(parent)
}

export function collapseAreaLabels(
  provinces: Set<string>,
  cities: Set<string>,
  area: Record<string, string[]>,
): string[] {
  const childMap = areaToParentChildMap(area)
  const merged = new Set<string>([...provinces, ...cities])
  return collapseHierarchyLabels(merged, childMap)
}

export function toggleHierarchyValue(
  selected: Set<string>,
  childMap: Map<string, string[]>,
  value: string,
  checked: boolean,
) {
  const parsed = parseHierarchyChildKey(value)
  if (parsed) {
    const { parent } = parsed
    const kids = childMap.get(parent) ?? []
    if (checked) {
      selected.add(value)
      if (kids.length > 0 && kids.every((kid) => selected.has(hierarchyChildKey(parent, kid)))) {
        selected.add(parent)
      }
    } else {
      selected.delete(value)
      selected.delete(parent)
    }
    return
  }

  const children = childMap.get(value)
  if (children !== undefined) {
    if (checked) {
      selected.add(value)
      children.forEach((child) => selected.add(hierarchyChildKey(value, child)))
    } else {
      selected.delete(value)
      children.forEach((child) => selected.delete(hierarchyChildKey(value, child)))
    }
    return
  }

  if (checked) selected.add(value)
  else selected.delete(value)
}

export function toggleAreaValue(
  provinces: Set<string>,
  cities: Set<string>,
  area: Record<string, string[]>,
  group: FilterGroup,
  value: string,
  checked: boolean,
) {
  if (group === 'provinces') {
    const cityList = area[value] ?? []
    if (checked) {
      provinces.add(value)
      cityList.forEach((city) => cities.add(city))
    } else {
      provinces.delete(value)
      cityList.forEach((city) => cities.delete(city))
    }
    return
  }

  if (group === 'cities') {
    if (checked) cities.add(value)
    else cities.delete(value)

    for (const [province, cityList] of Object.entries(area)) {
      if (!cityList.includes(value)) continue
      if (checked && cityList.every((city) => cities.has(city))) {
        provinces.add(province)
      } else {
        provinces.delete(province)
      }
    }
  }
}

export function matchesFilterSearch(label: string, query: string): boolean {
  const q = query.trim().toLowerCase()
  if (!q) return true
  return label.toLowerCase().includes(q)
}
