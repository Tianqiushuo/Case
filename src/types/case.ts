export type CaseType = 'standard' | 'nonstandard'

export type TypeFilter = 'standard' | 'nonstandard'

export type SortOption = '综合排序' | '按照规模排序'

export interface ProductAffiliationEntry {
  major: string
  minor: string
}

export interface CaseDetailSection {
  title: string
  content: string
  moduleClass: 'intro' | 'need' | 'solution' | 'effect'
  showSolutionImage?: boolean
}

export interface CaseItem {
  id: number
  name: string
  type: CaseType
  province: string
  city: string
  region?: string
  industry: string
  product: string
  productAffiliation?: ProductAffiliationEntry[]
  scaleNumber: number
  scale: string
  scaleDisplay: string
  fame: string
  imageReady: boolean
  summary: string
  value: string
  tags: string[]
  source: string
  updatedAt: string
  projectTime?: string
  salesOwner?: string
  projectBackground?: string
  requirements?: string
  solution?: string
  imagePath?: string
  detailSections?: CaseDetailSection[]
}

export interface TreeNode {
  label: string
  children: Array<TreeNode | string>
}

export type FilterGroup = 'provinces' | 'cities' | 'industry' | 'product' | 'scale'

export interface SelectedFilters {
  provinces: Set<string>
  cities: Set<string>
  industry: Set<string>
  product: Set<string>
  scale: Set<string>
}

export interface DetailedCaseSeed {
  name: string
  city: string
  hospitalType: string
  product: string
  scale: string
  scaleNumber: number
  imagePath?: string
  projectBackground: string
  requirements: string
  solution: string
  value: string
}
