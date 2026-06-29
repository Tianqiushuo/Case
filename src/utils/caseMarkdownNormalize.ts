/**
 * 案例正文展示前清洗：修复 OCR/流水线污染的 Markdown，避免 ** 泄漏与分点粘连。
 */

/** 去掉 Word/PPT 私有区 bullet（U+F0xx）、零宽符等 */
export function stripPrivateUseBullets(text: string): string {
  return (text || '')
    .replace(/[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]/g, '')
    .replace(/\ufffd/g, '')
    .replace(/[\uf0b7\uf0a7\uf076\uf06c\uf06e\uf0ae\uf0d8\uf0fc]/g, '\n- ')
    .replace(/[:：]{2,}/g, '：')
}

/** 去掉「原文 - 客户 - 模块」重复段、尾部串案垃圾 */
export function stripCaseContentPollution(text: string): string {
  let t = (text || '').replace(/\r\n/g, '\n')
  t = t.replace(/\n?#\s*原文\s*[-—]\s*[^\n]+/g, '')
  t = t.replace(/\n\*\*:\s*-\s*\*\*[\s\S]*$/m, '')
  t = t.replace(/\*\*:-\s*\*\*[^*]+\*\*[\s\S]*$/m, '')
  return t.trim()
}

/** 修复 `## - 标题 - :` 等非标准标题行 */
export function normalizeCaseHeadings(text: string): string {
  return (text || '').replace(
    /^#{1,6}\s*-\s*(.+?)\s*-\s*[:：]\s*/gm,
    '### $1\n\n',
  )
}

/** 修复孤立 **、**: 粘连等 OCR 残片 */
export function repairOrphanAsterisks(text: string): string {
  let t = text || ''
  t = t.replace(/\*\*:\*\*/g, '：')
  t = t.replace(/\*\*(?=[,，;；、])/g, '')
  t = t.replace(/([,，;；])\*\*/g, '$1')
  t = t.replace(/ \*\*[:：]\s*/g, '\n\n')
  t = t.replace(/(?<=[^\n])\s+(?=\*\*[^*\n]{2,40}\*\*[:：])/g, (match, offset, str) => {
    const before = str.slice(Math.max(0, offset - 8), offset)
    if (/\d+、\s*$/.test(before) || /-\s*$/.test(before)) return match
    return '\n\n'
  })
  return t
}

/** 修复 ` **:标签…**:**`、`,**标签**:**` 等历史流水线残片 */
export function repairLegacyBoldFragments(text: string): string {
  let t = text || ''
  t = t.replace(
    / \*\*[:：]\s*\*\*([^*]+)\*\*[:：]\s*\*\*\s*/g,
    '\n\n- **$1**：',
  )
  t = t.replace(
    /,\s*\*\*,\s*\*\*([^*]+)\*\*[:：]\s*\*\*([^*\n]+)\*\*/g,
    '\n\n- **$1**：$2',
  )
  t = t.replace(/ \*\*[:：]([^\n*]+?)\*\*[:：]\s*\*\*\s*/g, (_m, inner: string) => {
    const labelMatch = inner.match(/^([\u4e00-\u9fff]{2,12})([\s\S]*)$/)
    if (labelMatch) {
      return `\n\n- **${labelMatch[1].trim()}**：${labelMatch[2].trim()}\n\n`
    }
    return `\n\n- ${inner.trim()}\n\n`
  })
  t = t.replace(/\*\*([^*]{2,24})\*\*[:：]\s*\*\*([^*\n]+)\*\*/g, '\n\n- **$1**：$2')
  // 认证信息同步…**:** 正文
  t = t.replace(
    /(?:^|\n)((?:[\u4e00-\u9fff]{2,8})([\u4e00-\u9fff][^*\n]{0,80}?))\*\*:\*\*\s+/g,
    '\n- **$2**：$3\n',
  )
  t = t.replace(/([\u4e00-\u9fff]{2,16})\*\*:\*\*([^,\n*]+)/g, '\n- **$1**：$2')
  return t
}

/** 无 ** 包裹的「短标签+长描述：」行提升为列表项 */
export function promotePlainLabelLines(text: string): string {
  return (text || '').replace(
    /(?:^|\n)([\u4e00-\u9fff]{2,4})([\u4e00-\u9fff][^：\n]{3,}?)：\s+/g,
    '\n- **$1**：$2',
  )
}

/** 列表项正文中嵌入的「标签：」再拆为子项 */
export function splitEmbeddedListLabels(text: string): string {
  return (text || '').replace(
    /(- \*\*[^*]+\*\*：)([\u4e00-\u9fff]{2,10})：\s*/g,
    '$1\n- **$2**：',
  )
}

/** 同行/同段多个「标签：」拆为列表项（仅全角冒号，避免误伤半角时间等） */
export function expandInlineLabelColons(text: string): string {
  let t = text || ''
  t = t.replace(/,\s*([\u4e00-\u9fff]{2,14})：/g, '\n- **$1**：')
  t = t.replace(/,\s*([\u4e00-\u9fff]{2,14})\s+：\s*/g, '\n- **$1**：')
  t = t.replace(/([^\n])\s+([\u4e00-\u9fff]{2,12})：\s+/g, '$1\n- **$2**：')
  t = t.replace(/([\u4e00-\u9fff])\s+([\u4e00-\u9fff]{2,12})：\s+/g, '$1\n- **$2**：')
  t = t.replace(/,\s*[:：]\s*/g, '\n')
  t = t.replace(/,\*\*[:：]/g, '\n\n')
  return t
}

/** 将同一行内多个 `**标签**:` 拆成多行 */
export function splitConcatenatedBoldPoints(text: string): string {
  const src = (text || '').trim()
  if (!src) return ''
  const matches = [...src.matchAll(/\*\*[^*\n]{2,40}\*\*[:：]/g)]
  if (matches.length < 2) return src
  const parts: string[] = []
  let last = 0
  for (const m of matches) {
    const idx = m.index ?? 0
    if (idx > last) {
      const chunk = src.slice(last, idx).trim()
      if (chunk) parts.push(chunk)
    }
    last = idx
  }
  const tail = src.slice(last).trim()
  if (tail) parts.push(tail)
  return parts.join('\n\n')
}

/** `**标签**:` 行转为 Markdown 列表项，便于分点换行 */
export function boldLabelsToListItems(text: string): string {
  const lines = (text || '').split('\n')
  const out: string[] = []
  for (const line of lines) {
    const trimmed = line.trim()
    if (!trimmed) {
      out.push('')
      continue
    }
    const m = trimmed.match(/^\*\*([^*]+?)(?:[:：]\*\*|\*\*[:：])\s*(.*)$/)
    if (m) {
      const body = m[2].replace(/\*\*/g, '').trim()
      out.push(`- **${m[1].trim()}**：${body}`)
      continue
    }
    const m2 = trimmed.match(/^\*\*([^*]+)\*\*[:：]\s*(.*)$/)
    if (m2) {
      const body = m2[2].replace(/\*\*/g, '').trim()
      out.push(`- **${m2[1].trim()}**：${body}`)
      continue
    }
    out.push(line)
  }
  return out.join('\n')
}

/** 同行 `1、…；2、…` / `1.…；2.…` 小分点换行（不拆 section） */
export function normalizeEnumeratedListBreaks(text: string): string {
  let t = text || ''
  if (/(?:\d+、[\s\S]*?[；;]\s*){1,}\d+、/.test(t)) {
    t = t.replace(/[；;]\s*(\d+)、\s*/g, '\n$1、 ')
  }
  if (/(?:\d+\.\s*[^；;\n]+[；;]\s*){1,}\d+\./.test(t)) {
    t = t.replace(/[；;]\s*(\d+)\.\s*/g, '\n$1. ')
  }
  return t
}

/** `1、 **标题：** 正文` / `1、 **标题** 正文` → 列表项 */
export function formatChineseNumberedItems(text: string): string {
  const lines = (text || '').split('\n')
  const out: string[] = []
  for (const line of lines) {
    const trimmed = line.trim()
    if (!trimmed) {
      out.push('')
      continue
    }
    const bold = trimmed.match(/^(\d+)、\s*\*\*([^*]+?)(?:[:：]\*\*|\*\*[:：])\s*(.*)$/)
    if (bold) {
      out.push(`- **${bold[2].trim()}**：${bold[3].trim()}`)
      continue
    }
    const plain = trimmed.match(/^(\d+)、\s*([\u4e00-\u9fffA-Za-z0-9（）()、·\s]{2,24})[:：]\s*(.*)$/)
    if (plain) {
      out.push(`- **${plain[2].trim()}**：${plain[3].trim()}`)
      continue
    }
    out.push(line)
  }
  return out.join('\n')
}

/** 段内独立出现的 `**小标题**` 拆为单独段落（无冒号类） */
export function splitInlineBoldHeadings(text: string): string {
  let t = text || ''
  t = t.replace(/([。；;!?])\s*(\*\*[^*\n]{2,40}\*\*)\s+/g, '$1\n\n$2\n\n')
  t = t.replace(
    /([^\n*-])\s+(\*\*[^*\n]{2,40}\*\*)\s+(?=[\u4e00-\u9fffA-Za-z（(])/g,
    (match, before, bold) => {
      if (before === '、' || before === '。') return match
      return `${before}\n\n${bold}\n\n`
    },
  )
  return t
}

/** 清理空列表项与多余空行 */
function cleanupListArtifacts(text: string): string {
  return (text || '')
    .replace(/^-\s*$/gm, '')
    .replace(/\n-\s*\n/g, '\n')
    .replace(/\n-\s*$/gm, '')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
}

/** 独立成行的 `**小标题**` 转为列表项，便于与正文分段 */
export function standaloneBoldToListItems(text: string): string {
  const lines = (text || '').split('\n')
  return lines
    .map((line) => {
      const m = line.trim().match(/^\*\*([^*\n]{2,40})\*\*$/)
      if (m) return `- **${m[1].trim()}**`
      return line
    })
    .join('\n')
}

/** 展示前总入口 */
export function normalizeCaseMarkdown(content: string | null | undefined): string {
  let t = (content || '').trim()
  if (!t) return ''
  t = stripCaseContentPollution(t)
  t = stripPrivateUseBullets(t)
  t = normalizeCaseHeadings(t)
  t = normalizeEnumeratedListBreaks(t)
  t = formatChineseNumberedItems(t)
  t = repairOrphanAsterisks(t)
  t = repairLegacyBoldFragments(t)
  t = splitInlineBoldHeadings(t)
  t = standaloneBoldToListItems(t)
  t = expandInlineLabelColons(t)
  t = splitConcatenatedBoldPoints(t)
  t = promotePlainLabelLines(t)
  t = boldLabelsToListItems(t)
  t = splitEmbeddedListLabels(t)
  return cleanupListArtifacts(t)
}
