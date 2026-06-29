import type { CaseDetailSection, CaseItem } from '../types/case'
import { normalizeCaseMarkdown } from './caseMarkdownNormalize'

export type { CaseDetailSection } from '../types/case'

/** 仅「1、标题：」形式拆为大段；「1. …；2. …」小分点保留在同一块内 */
const MAJOR_NUMBERED_BLOCK_RE =
  /(?:^|\n)\s*(\d+)、\s*([\u4e00-\u9fff]{2,24}?)[：:]\s*/gm

function asStoredText(content: string | null | undefined): string {
  return content ?? ''
}

/** 将 Markdown 按文档内可见标题拆段，不映射四段模块名 */
export function splitMarkdownSections(markdown: string): Array<{ title: string; body: string }> {
  const text = (markdown || '').trim()
  if (!text) return []

  const parts = text.split(/\n(?=#{1,6}\s+)/)
  const sections: Array<{ title: string; body: string }> = []

  for (const part of parts) {
    const trimmed = part.trim()
    if (!trimmed) continue

    const heading = trimmed.match(/^#{1,6}\s+(.+?)(?:\n|$)/)
    if (heading) {
      sections.push({
        title: heading[1].replace(/\*\*/g, '').trim(),
        body: trimmed.slice(heading[0].length).trim(),
      })
      continue
    }

    const bracket = trimmed.match(/^【([^】]{2,40})】\s*(?:\n|$)([\s\S]*)$/)
    if (bracket) {
      sections.push({ title: bracket[1].trim(), body: bracket[2].trim() })
      continue
    }

    const numbered = trimmed.match(/^(\d+)、\s*([\u4e00-\u9fff]{2,24}?)[：:]\s*([\s\S]*)$/)
    if (numbered && numbered[3].trim()) {
      sections.push({
        title: `${numbered[1]}、${numbered[2].trim()}`,
        body: numbered[3].trim(),
      })
      continue
    }

    const boldLine = trimmed.match(/^\*\*([^*\n]{2,40})\*\*\s*(?:\n|$)([\s\S]+)$/)
    if (boldLine && boldLine[2].trim().length >= 8) {
      sections.push({ title: boldLine[1].trim(), body: boldLine[2].trim() })
      continue
    }

    const colonTitle = trimmed.match(/^([\u4e00-\u9fffA-Za-z0-9（）()·]{2,20})[：:]\s*\n([\s\S]+)$/)
    if (colonTitle && colonTitle[2].trim().length >= 8) {
      sections.push({ title: colonTitle[1].trim(), body: colonTitle[2].trim() })
      continue
    }

    sections.push({ title: '', body: trimmed })
  }

  return sections
}

function splitNumberedBlocks(markdown: string): Array<{ title: string; body: string }> {
  const text = (markdown || '').trim()
  if (!text) return []

  const markers = [...text.matchAll(MAJOR_NUMBERED_BLOCK_RE)]
  if (markers.length < 2) return []

  const items: Array<{ title: string; body: string }> = []
  for (let i = 0; i < markers.length; i += 1) {
    const match = markers[i]
    const start = (match.index ?? 0) + match[0].length
    const end = i + 1 < markers.length ? markers[i + 1].index ?? text.length : text.length
    const body = text.slice(start, end).trim()
    const title = `${match[1]}、${match[2].trim()}`
    if (title || body) items.push({ title, body })
  }
  return items
}

function appendParsedSections(
  target: CaseDetailSection[],
  markdown: string,
  moduleClass: CaseDetailSection['moduleClass'],
  options?: { showSolutionImage?: boolean },
) {
  const cleaned = normalizeCaseMarkdown(markdown)
  const numbered = splitNumberedBlocks(cleaned)
  const parts = numbered.length >= 2 ? numbered : splitMarkdownSections(cleaned)
  const list = parts.length ? parts : cleaned.trim() ? [{ title: '', body: cleaned.trim() }] : []
  let imageAttached = false

  for (const part of list) {
    if (!part.title && !part.body.trim()) continue
    const section: CaseDetailSection = {
      title: part.title.trim(),
      content: part.body,
      moduleClass,
      showSolutionImage: false,
    }
    if (options?.showSolutionImage && !imageAttached && moduleClass === 'solution') {
      section.showSolutionImage = true
      imageAttached = true
    }
    target.push(section)
  }
}

/** 回退：合并 JSON 四列正文后按原始标题切分，不再按四段模块名分别套标题 */
function buildFallbackSections(item: CaseItem): CaseDetailSection[] {
  const chunks: Array<{ text: string; moduleClass: CaseDetailSection['moduleClass'] }> = []
  const intro = asStoredText(item.projectBackground || item.summary).trim()
  const requirements = asStoredText(item.requirements).trim()
  const solution = asStoredText(item.solution).trim()
  const effect = asStoredText(item.value).trim()

  if (intro) chunks.push({ text: intro, moduleClass: 'intro' })
  if (requirements) chunks.push({ text: requirements, moduleClass: 'need' })
  if (solution) chunks.push({ text: solution, moduleClass: 'solution' })
  if (effect) chunks.push({ text: effect, moduleClass: 'effect' })

  const sections: CaseDetailSection[] = []
  for (const chunk of chunks) {
    appendParsedSections(sections, chunk.text, chunk.moduleClass, {
      showSolutionImage: chunk.moduleClass === 'solution' && Boolean(item.imagePath),
    })
  }

  if (!sections.length && item.imagePath) {
    sections.push({
      title: '',
      content: '',
      moduleClass: 'solution',
      showSolutionImage: true,
    })
  }

  return sections
}

export function buildCaseDetailSections(item: CaseItem, _companyName: string): CaseDetailSection[] {
  if (item.detailSections?.length) {
    let solutionImageAttached = false
    return item.detailSections.map((section) => {
      const showSolutionImage =
        section.moduleClass === 'solution' && Boolean(item.imagePath) && !solutionImageAttached
      if (showSolutionImage) solutionImageAttached = true
      return {
        ...section,
        title: (section.title || '').trim(),
        content: normalizeCaseMarkdown(asStoredText(section.content)),
        showSolutionImage: section.showSolutionImage ?? showSolutionImage,
      }
    })
  }

  if (item.type !== 'standard') {
    const summary = asStoredText(item.summary).trim()
    if (!summary) return []
    const sections: CaseDetailSection[] = []
    appendParsedSections(sections, summary, 'intro')
    return sections
  }

  return buildFallbackSections(item)
}
