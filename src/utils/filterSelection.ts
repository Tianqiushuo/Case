import type { FilterGroup, TreeNode } from '../types/case'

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

export function isParentFullySelected(
  parent: string,
  childMap: Map<string, string[]>,
  selected: Set<string>,
): boolean {
  const children = childMap.get(parent) ?? []
  if (!children.length) return selected.has(parent)
  return selected.has(parent) || children.every((child) => selected.has(child))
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
      children.forEach((child) => covered.add(child))
      covered.add(parent)
    }
  }

  for (const value of selected) {
    if (!covered.has(value)) labels.push(value)
  }
  return labels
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
  const children = childMap.get(value)
  if (children) {
    if (checked) {
      selected.add(value)
      children.forEach((child) => selected.add(child))
    } else {
      selected.delete(value)
      children.forEach((child) => selected.delete(child))
    }
    return
  }

  if (checked) {
    selected.add(value)
    for (const [parent, kids] of childMap) {
      if (kids.includes(value) && kids.every((kid) => selected.has(kid))) {
        selected.add(parent)
      }
    }
    return
  }

  selected.delete(value)
  for (const [parent, kids] of childMap) {
    if (kids.includes(value)) selected.delete(parent)
  }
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
