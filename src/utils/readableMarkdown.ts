/**
 * Agent 式可读性排版：将 PPT 抽取的密排正文转为带换行、图标分点的 Markdown。
 * 仅在前端展示层运行，不修改落库数据，不使用 Python 解析。
 */

import {
  cleanEffectDisplay,
  cleanRequirementsDisplay,
  cleanSolutionDisplay,
  normalizeNumberedListBoundaries,
  normalizeParenNumberedBoundaries,
  stripPptPollution,
} from './caseContent.ts'

export type EnrichKind = 'requirements' | 'solution' | 'effect'

const DESIGN_TITLE =
  /[\u4e00-\u9fff]{2,14}(?:设计|方案|部署|运维|建设|组网|架构|回传|覆盖|改造|优化|亮点|优势|实施|接入|管控|划分|保证|漫游|认证|安全|可靠|扩展|管控|性价比)/

const PLAIN_TITLE_SUFFIX =
  /(?:网络|管理|系统|方案|认证|安全|覆盖|接入|运维|组网|建设|部署|可视|平台|体验|信息网|体系|设计|环境|效果|展示)/

const PLAIN_TITLE_SECTION_MARKER = new RegExp(
  `(?:^|[。；;!！?？]\\s+)([\\u4e00-\\u9fff]{2,18}${PLAIN_TITLE_SUFFIX.source})\\s+`,
  'g',
)

const CLAUSE_STARTER = /^(各个|系统内置|此外|通过|分行|网点|无线|认证|采用|为|总行|省|市|部署|实现)/

const TOPOLOGY_DIAGRAM_LINE =
  /(?:网络控制器|服务器群|审计数据中心|防火墙|控制器管理隧道|AP管理隧道|上网行为管理|无线|\*\*internet\*\*)/

const BULLET_ICON = '▸'

/** 行首已有 N、 编号列表（≥2 条）时不走冒号短标签切分，避免宿州农行类错乱 */
function hasStructuredNumberedList(text: string, minItems = 2): boolean {
  const matches = text.match(/(?:^|\n)\s*[1-9]\d?[、.．]\s*\S/gm)
  return (matches?.length ?? 0) >= minItems
}

/** PPT 手工编号 ①②③（如桂发祥方案三条） */
function hasCircleNumberedList(text: string, minItems = 2): boolean {
  return (text.match(/[①②③④⑤⑥⑦⑧⑨⑩⑪⑫]/g)?.length ?? 0) >= minItems
}

/** API 清洗后 1引入 / 2搭建 类编号（数字紧贴中文，无顿号） */
function hasDigitLeadList(text: string, minItems = 2): boolean {
  return (text.match(/(?:^|\n)\s*\d+(?=[\u4e00-\u9fff])/g)?.length ?? 0) >= minItems
}

const CIRCLE_DIGITS = '①②③④⑤⑥⑦⑧⑨⑩⑪⑫'

function digitToCircle(digit: string): string {
  const n = Number.parseInt(digit, 10)
  if (n >= 1 && n <= CIRCLE_DIGITS.length) return CIRCLE_DIGITS[n - 1]
  return digit
}

function splitCircleNumberedItems(text: string): Array<{ title: string; body: string }> | null {
  const markers = [...text.matchAll(/[①②③④⑤⑥⑦⑧⑨⑩⑪⑫]/g)]
  if (markers.length < 2) return null

  const items: Array<{ title: string; body: string }> = []
  for (let i = 0; i < markers.length; i += 1) {
    const marker = markers[i][0]
    const start = (markers[i].index ?? 0) + marker.length
    const end = i + 1 < markers.length ? markers[i + 1].index ?? text.length : text.length
    const body = stripTopologyTail(
      text
        .slice(start, end)
        .trim()
        .replace(/^[；;]\s*/, '')
        .replace(/[；;]\s*$/, ''),
    )
    if (body.length >= 4) items.push({ title: marker, body })
  }
  return items.length >= 2 ? items : null
}

function formatCircleNumberedItems(items: Array<{ title: string; body: string }>): string {
  return items
    .map((item) => {
      const body = cleanListItemBody(item.body)
      const label = /^\d+$/.test(item.title) ? digitToCircle(item.title) : item.title
      return `**${BULLET_ICON} ${label}** ${body}`
    })
    .filter((line) => line.length > 6)
    .join('\n\n')
}

function splitDigitLeadItems(text: string): Array<{ title: string; body: string }> | null {
  const markers = [...text.matchAll(/(?:^|[\n；;。！？!?])\s*(\d+)(?=[\u4e00-\u9fff])/g)]
  if (markers.length < 2) return null

  const items: Array<{ title: string; body: string }> = []
  for (let i = 0; i < markers.length; i += 1) {
    const digit = markers[i][1]
    const start = (markers[i].index ?? 0) + markers[i][0].length
    const end = i + 1 < markers.length ? markers[i + 1].index ?? text.length : text.length
    const body = stripTopologyTail(
      text
        .slice(start, end)
        .trim()
        .replace(/^[；;]\s*/, '')
        .replace(/[；;]\s*$/, ''),
    )
    if (body.length >= 4) items.push({ title: digit, body })
  }
  return items.length >= 2 ? items : null
}

function pickIcon(_title?: string): string {
  return BULLET_ICON
}

function normalizeDensePunctuation(text: string, options?: { preserveLineBreaks?: boolean }): string {
  const normalized = text
    .replace(/[。．]{2,}/g, '。')
    .replace(
      options?.preserveLineBreaks
        ? /([。；;!！?？])[ \t]{2,}/g
        : /([。；;!！?？])\s{2,}/g,
      '$1 ',
    )
    .replace(/\s+([。；;!！?？])/g, '$1')
    .replace(/\s+([、，,；;：:])/g, '$1 ')
    .replace(/([、，,；;：:])\s+/g, '$1 ')
  if (options?.preserveLineBreaks) {
    return normalized
      .replace(/[^\S\n]+/g, ' ')
      .replace(/ *\n */g, '\n')
      .trim()
  }
  return normalized.replace(/\s+/g, ' ').trim()
}

const BOLD_SECTION_HEADER =
  /(?:\*\*(\d+)\*\*\s+|\s(\d+)\s+)?\*\*([^*\n]{2,24})\*\*\s*(?:[：:，,]|(?=[\u4e00-\u9fff（(]))/g

function hasBoldSectionHeaders(text: string): boolean {
  return [...text.matchAll(BOLD_SECTION_HEADER)].length >= 2
}

/** 段内「；1、…2、…」或换行后嵌套「1、…」按子点换行 */
function formatNestedNumberedSubItems(body: string): string {
  let nestedStart = body.search(/[；;]\s*1[、.．]/)
  if (nestedStart < 0) {
    nestedStart = body.search(/\n\s*1[、.．]/)
  }
  if (nestedStart < 0) return body
  const intro = body.slice(0, nestedStart).trim().replace(/[；;]\s*$/, '')
  if (!intro || intro.length < 8) return body
  const nestedPart = body.slice(nestedStart).replace(/^[；;\s]+/, '').trim()
  const nested = splitNumberedItems(nestedPart)
  if (!nested || nested.length < 2) return body
  const subs = nested
    .map((item) => `- ${cleanPptSectionBody(cleanListItemBody(item.body))}`)
    .join('\n\n')
  return `${intro}\n\n${subs}`
}

function formatTriangleSubBullets(body: string): string {
  let result = body
  if (/▲/.test(body)) {
    const parts = body
      .split(/\s*▲\s*/)
      .map((p) => cleanPptSectionBody(p))
      .filter((p) => p.length >= 4)
    if (parts.length >= 2) {
      result = parts.join('\n\n')
    } else {
      result = body.replace(/\s*▲\s*/g, ' ').trim()
    }
  }
  return formatNestedNumberedSubItems(result)
}

/** **便捷上网**：… / **2** **极简运维**：… 类 PPT 加粗分节 */
function splitBoldSectionItems(text: string): Array<{ title: string; body: string }> | null {
  const markers = [...text.matchAll(BOLD_SECTION_HEADER)]
  if (markers.length < 2) return null

  const items: Array<{ title: string; body: string }> = []
  for (let i = 0; i < markers.length; i += 1) {
    const title = cleanSectionTitle((markers[i][3] || markers[i][1] || '').trim())
    if (!title || title.length < 2) continue
    const start = (markers[i].index ?? 0) + markers[i][0].length
    const end = i + 1 < markers.length ? markers[i + 1].index ?? text.length : text.length
    const body = formatTriangleSubBullets(
      cleanPptSectionBody(stripTopologyTail(text.slice(start, end).trim())),
    )
    if (body.length >= 4) items.push({ title, body })
  }
  return items.length >= 2 ? items : null
}

/** PPT 解决方案：无加粗小标题行 + 正文粘连（整体网络 … 高速可靠的企业信息网络 …） */
function splitPptPlainTitleSections(
  text: string,
): Array<{ title: string; body: string }> | null {
  if (hasCircleNumberedList(text) || hasDigitLeadList(text)) return null
  if (!text || text.includes('**') && (text.match(/\*\*/g) || []).length >= 4) return null
  const markers = [...text.matchAll(PLAIN_TITLE_SECTION_MARKER)]
  if (markers.length < 2) return null

  const items: Array<{ title: string; body: string }> = []
  for (let i = 0; i < markers.length; i += 1) {
    const title = cleanSectionTitle((markers[i][1] || '').trim())
    if (!title || title.length < 2) continue
    const start = (markers[i].index ?? 0) + markers[i][0].length
    const end = i + 1 < markers.length ? markers[i + 1].index ?? text.length : text.length
    const body = cleanPptSectionBody(stripTopologyTail(text.slice(start, end).trim()))
    if (body.length < 8) return null
    items.push({ title, body })
  }
  return items.length >= 2 ? items : null
}

/** PPT 三角符号分节：▲ 标题 ：正文 */
function splitTriangleBulletItems(text: string): Array<{ title: string; body: string }> | null {
  if (!/▲/.test(text) || hasBoldSectionHeaders(text)) return null
  const parts = text
    .split(/\s*▲\s*/)
    .map((p) => p.trim())
    .filter((p) => p.length >= 8)
  if (parts.length < 2) return null

  const items: Array<{ title: string; body: string }> = []
  for (const part of parts) {
    const m = part.match(/^(.{2,32}?)\s*[：:]\s*([\s\S]+)$/)
    if (!m) continue
    const title = cleanSectionTitle(m[1].trim())
    const body = stripTopologyTail(cleanListItemBody(m[2].trim()))
    if (title && body.length >= 4) items.push({ title, body })
  }
  return items.length >= 2 ? items : null
}

function stripTopologyTail(text: string): string {
  let result = text.trim()

  result = result.replace(
    /\s+\d{1,2}\s+\*\*[^*]{2,24}(?:中心|总部|分行|支行|网点)[^*]*\*\*.*$/s,
    '',
  )

  const diagramIdx = result.search(
    /[；;]\s*(?:\*\*[^*]+\*\*\s+)?(?:网络控制器|服务器群|审计数据中心)/,
  )
  if (diagramIdx >= 0) {
    const tail = result.slice(diagramIdx)
    if (TOPOLOGY_DIAGRAM_LINE.test(tail) && !/(?:部署|统一管理|旁挂|内置|实现)/.test(tail.slice(0, 40))) {
      result = result.slice(0, diagramIdx).trim()
    }
  }

  return result.replace(/[；;]\s*$/s, '').replace(/\s+\d{1,2}\s*$/s, '').trim()
}

function extractLeadingIntro(text: string): { intro: string; body: string } {
  const trimmed = text.trim()
  // 以 1、2、 开头的整段为编号列表，勿把条内句号误切成「导语 + 后续列表」
  if (/^\d+[、.．]/.test(trimmed)) {
    return { intro: '', body: trimmed }
  }
  const match = trimmed.match(/^([\s\S]{20,}?)(?<=[。！？!?])\s+(\d+[、.．][\s\S]*)$/)
  if (match) {
    return { intro: match[1].trim(), body: match[2].trim() }
  }
  return { intro: '', body: trimmed }
}

function dedupeTitleFromBody(title: string, body: string): string {
  let cleaned = body.replace(/^\*+\s*/, '').trim()
  const escaped = title.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  cleaned = cleaned
    .replace(new RegExp(`^\\*{0,2}${escaped}[：:]\\*{0,2}\\s*`), '')
    .replace(new RegExp(`^${escaped}[：:]\\s*`), '')
    .replace(/^\*+\s*[^*]+[：:]\s*\*+\s*/, '')
  if (title && cleaned.startsWith(title)) {
    cleaned = cleaned.slice(title.length).replace(/^[：:\s]+/, '').trim()
  }
  return cleaned.trim()
}

/** 1. **标题：** / 2. **标题**： 等 PPT 编号加粗标题（冒号可在 ** 内或外） */
const NUMBERED_BOLD_TITLE =
  /(\d+)[、.．]\s*\*{0,2}\s*([^*\n：:]{2,24})\*{0,2}\s*[：:]\s*/g

/** 识别 1、**标题：** / **1、标题：** 类 PPT 加粗编号标题 */
function splitBoldNumberedItems(text: string): Array<{ title: string; body: string }> | null {
  const pattern = NUMBERED_BOLD_TITLE
  const markers = [...text.matchAll(pattern)]
  if (markers.length < 2) return null

  const items: Array<{ title: string; body: string }> = []
  for (let i = 0; i < markers.length; i += 1) {
    const title = markers[i][2].trim()
    const start = (markers[i].index ?? 0) + markers[i][0].length
    const end = i + 1 < markers.length ? markers[i + 1].index ?? text.length : text.length
    let body = dedupeTitleFromBody(
      title,
      stripTopologyTail(text.slice(start, end).trim().replace(/^[；;]\s*/, '').replace(/[；;]\s*$/, '')),
    )
    body = formatNestedNumberedSubItems(body)
    if (body.length >= 4) items.push({ title, body })
  }
  return items.length >= 2 ? items : null
}

/** 行首编号不足或会吞并行内「2、」时，改用空白/分号后的编号切分 */
function pickNumberedListMarkers(text: string): RegExpMatchArray[] {
  const whitespaceMarkers = [...text.matchAll(/(?:^|\s)(\d+)[、.．]/g)]
  const lineMarkers = [...text.matchAll(/(?:^|[\n\r])\s*(\d+)[、.．]/gm)]

  if (lineMarkers.length < 2) return whitespaceMarkers.length >= 2 ? whitespaceMarkers : []
  if (whitespaceMarkers.length < 2) return lineMarkers
  if (whitespaceMarkers.length > lineMarkers.length) return whitespaceMarkers

  for (let i = 0; i < lineMarkers.length; i += 1) {
    const start = (lineMarkers[i].index ?? 0) + lineMarkers[i][0].length
    const end = i + 1 < lineMarkers.length ? lineMarkers[i + 1].index ?? text.length : text.length
    if (/(?:^|\s)\d+[、.．]/.test(text.slice(start, end))) return whitespaceMarkers
  }
  return lineMarkers
}

function splitNumberedItems(text: string): Array<{ title: string; body: string }> | null {
  const markers = pickNumberedListMarkers(text)
  if (markers.length < 2) return null

  const items: Array<{ title: string; body: string }> = []
  for (let i = 0; i < markers.length; i += 1) {
    const num = markers[i][1] || markers[i][2]
    const start = (markers[i].index ?? 0) + markers[i][0].length
    const end = i + 1 < markers.length ? markers[i + 1].index ?? text.length : text.length
    const chunk = stripTopologyTail(text.slice(start, end).trim())
    if (chunk.length >= 4) items.push({ title: num, body: chunk })
  }
  return items.length >= 2 ? items : null
}

/** 清洗后 2、3、4 号常被替换成顿号，仅保留 1、 时按子句重新切分 */
function splitMergedNumberedItems(text: string): Array<{ title: string; body: string }> | null {
  const trimmed = text.trim()
  const head = trimmed.match(/^(\d+)[、.．]\s*/)
  if (!head) return null

  const standard = splitNumberedItems(trimmed)
  if (standard && standard.length >= 2) return standard

  const rest = trimmed.slice(head[0].length)
  const segments = rest.split('、')
  if (segments.length < 2) return null

  const parts: string[] = []
  let buf = ''
  for (const segment of segments) {
    const piece = segment.trim()
    if (!piece) continue
    if (buf && CLAUSE_STARTER.test(piece) && buf.length >= 24) {
      parts.push(buf.trim())
      buf = piece
    } else {
      buf = buf ? `${buf}、${piece}` : piece
    }
  }
  if (buf) parts.push(stripTopologyTail(buf.trim()))

  const bodies = parts.filter((p) => p.length >= 12)
  if (bodies.length < 2) return null
  return bodies.map((body, index) => ({ title: String(index + 1), body }))
}

/** PPT 客户需求：导语…诉求： + 无线覆盖：… / 统一管理：… */
function normalizeCollapsedColonLabels(tail: string): string {
  const colonIndices = [...tail.matchAll(/[：:]/g)].map((m) => m.index ?? 0)
  if (colonIndices.length < 2) return tail
  let result = tail
  for (let c = 1; c < colonIndices.length; c += 1) {
    const colonIdx = colonIndices[c]
    const labelMatch = result
      .slice(Math.max(0, colonIdx - 4), colonIdx)
      .match(/([\u4e00-\u9fff]{2,4})$/)
    if (!labelMatch) continue
    const labelStart = colonIdx - labelMatch[1].length
    if (labelStart > 0 && result[labelStart - 1] !== ' ') {
      result = `${result.slice(0, labelStart)} ${result.slice(labelStart)}`
    }
  }
  return result
}

function splitIntroColonLabeledRequirements(text: string): string | null {
  if (hasStructuredNumberedList(text)) return null
  const lines = text
    .trim()
    .split(/\n+/)
    .map((line) => line.trim())
    .filter(Boolean)
  if (lines.length >= 3 && /[：:]$/.test(lines[0])) {
    const items: Array<{ title: string; body: string }> = []
    for (let i = 1; i < lines.length; i += 1) {
      const m = lines[i].match(/^([\u4e00-\u9fff]{2,10})[：:]\s*(.+)$/)
      if (!m) break
      items.push({ title: m[1], body: m[2].trim() })
    }
    if (items.length >= 2) {
      const bullets = items.map((it) => `**${BULLET_ICON} ${it.title}** ${it.body}`).join('\n\n')
      return `${lines[0]}\n\n${bullets}`
    }
  }

  const trimmed = text.trim()
  const introSplit = trimmed.match(/^([\s\S]+?[：:])\s*([\s\S]+)$/)
  if (!introSplit) return null
  const intro = introSplit[1].trim()
  const tail = normalizeCollapsedColonLabels(introSplit[2].trim())
  const markers = [...tail.matchAll(/(?:^|\s)([\u4e00-\u9fff]{2,4})[：:]\s*/g)]
  if (markers.length < 2) return null
  const items: Array<{ title: string; body: string }> = []
  for (let i = 0; i < markers.length; i += 1) {
    const title = markers[i][1]
    const start = (markers[i].index ?? 0) + markers[i][0].length
    const end = i + 1 < markers.length ? markers[i + 1].index ?? tail.length : tail.length
    const body = tail.slice(start, end).trim()
    if (body.length >= 4) items.push({ title, body })
  }
  if (items.length < 2) return null
  const bullets = items.map((it) => `**${BULLET_ICON} ${it.title}** ${it.body}`).join('\n\n')
  return `${intro}\n\n${bullets}`
}

function splitRequirementLabels(text: string): Array<{ title: string; body: string }> | null {
  const pattern = /([\u4e00-\u9fff]{2,12}需求)\s+/g
  const markers = [...text.matchAll(pattern)]
  if (markers.length < 2) return null

  const items: Array<{ title: string; body: string }> = []
  for (let i = 0; i < markers.length; i += 1) {
    const title = markers[i][1]
    const start = (markers[i].index ?? 0) + markers[i][0].length
    const end = i + 1 < markers.length ? markers[i + 1].index ?? text.length : text.length
    const body = text.slice(start, end).trim()
    if (body.length >= 4) items.push({ title, body })
  }
  return items.length >= 2 ? items : null
}

const RATIO_COLON_TOKEN = '\uE000RATIO\uE001'

function protectRatioColons(text: string): string {
  return text
    .replace(/全框1:1/g, `全框1${RATIO_COLON_TOKEN}1`)
    .replace(/(\d):(\d)/g, `$1${RATIO_COLON_TOKEN}$2`)
}

function restoreRatioColons(text: string): string {
  return text.split(RATIO_COLON_TOKEN).join(':')
}

function splitColonLabels(text: string): Array<{ title: string; body: string }> | null {
  if (hasStructuredNumberedList(text) || hasCircleNumberedList(text) || hasDigitLeadList(text)) {
    return null
  }
  const protectedText = protectRatioColons(text)
  const markers = [
    ...protectedText.matchAll(
      /(?:^|\s)([\u4e00-\u9fffA-Za-z·（）()][\u4e00-\u9fffA-Za-z0-9·（）()]{1,17}(?<!\d)[：:](?!\d))\s*/g,
    ),
  ]
  if (markers.length < 2) return null

  const items: Array<{ title: string; body: string }> = []
  for (let i = 0; i < markers.length; i += 1) {
    const title = restoreRatioColons(markers[i][1].replace(/[：:]$/, ''))
    if (/^(主要体现在|具体如下|要求如下|如下)$/.test(title)) continue
    const start = (markers[i].index ?? 0) + markers[i][0].length
    const end = i + 1 < markers.length ? markers[i + 1].index ?? protectedText.length : protectedText.length
    const body = restoreRatioColons(stripTopologyTail(protectedText.slice(start, end).trim()))
    if (body.length >= 4) items.push({ title, body })
  }
  return items.length >= 2 ? items : null
}

function splitParagraphBlocks(text: string): Array<{ title: string; body: string }> | null {
  const parts = text
    .split(/(?<=[。！？!?])\s+(?=[\u4e00-\u9fff]{2,14}(?:方式|采用|通过|无线|系统|部署|认证|内部|信锐))/)
    .map((p) => stripTopologyTail(p.trim()))
    .filter((p) => p.length >= 20)
  if (parts.length < 2) return null
  return parts.map((body) => ({ title: '', body }))
}

function splitDesignSections(text: string): Array<{ title: string; body: string }> | null {
  const splitRe = new RegExp(`(?<=[。；;!！?？])\\s+(?=${DESIGN_TITLE.source}[：:])`, 'g')
  const parts = text.split(splitRe).map((p) => p.trim()).filter(Boolean)
  if (parts.length < 2) return null

  const items: Array<{ title: string; body: string }> = []
  for (const part of parts) {
    const match = part.match(new RegExp(`^(${DESIGN_TITLE.source}[：:])([\\s\\S]*)$`))
    if (match) {
      items.push({ title: match[1].replace(/[：:]$/, ''), body: stripTopologyTail(match[2].trim()) })
    } else if (items.length === 0) {
      items.push({ title: '', body: part })
    }
  }
  return items.filter((it) => it.title || it.body).length >= 2 ? items : null
}

function splitSemicolonClauses(text: string, minParts = 2): string[] | null {
  const parts = text
    .split(/[；;]/)
    .map((s) => stripTopologyTail(s.replace(/^[。．.\d、\s]+/, '').trim()))
    .filter((s) => s.length >= 6)
  return parts.length >= minParts ? parts : null
}

function splitSentences(text: string, minParts = 2): string[] | null {
  const parts = text
    .split(/(?<=[。！？!?])\s+/)
    .map((s) => stripTopologyTail(s.trim()))
    .filter((s) => s.length >= 10)
  return parts.length >= minParts ? parts : null
}

/** 短分句（稀疏库/分号条目）不再拆「标题+正文」两行 */
function shouldInferShortTitle(body: string): boolean {
  const compact = body.replace(/\s+/g, '')
  if (compact.length <= 36) return false
  if (compact.length <= 52 && !/[。！？!?]/.test(compact)) return false
  return true
}

function inferShortTitle(body: string): string {
  if (!shouldInferShortTitle(body)) return ''

  const builtIn = body.match(/系统内置([\u4e00-\u9fff]{2,10})/)
  if (builtIn?.[1]) return builtIn[1]

  const labeled = body.match(/^([\u4e00-\u9fff]{2,14})(?:采用|通过|实现|部署|内置|提供)/)
  if (labeled?.[1] && labeled[1].length >= 4) {
    const title = labeled[1]
    if (title.length / body.replace(/\s+/g, '').length < 0.55) return title
  }

  const keyword = body.match(
    /(?:保障|实现|提供|采用|配置|通过|满足|支持|内置)([\u4e00-\u9fff]{4,12})/,
  )
  if (keyword?.[1] && !/^[\u5bf9\u5c06\u5728\u4e8e\u4e3a\u628a\u4ece]/.test(keyword[1])) {
    return keyword[1]
  }

  return ''
}

function normalizeLabelBody(text: string): string {
  return text.replace(/[\s*#_\-—；;，,。．.!！?？：:、]/g, '')
}

function isSameLabelAndBody(label: string, body: string): boolean {
  const left = normalizeLabelBody(label)
  const right = normalizeLabelBody(body)
  if (!left || !right) return false
  if (left === right) return true
  if (left.length >= 4 && right.startsWith(left)) {
    const remainder = right.slice(left.length)
    return remainder.length <= 2
  }
  return false
}

/** 避免「▸ 上百」与正文拆成两行、或标题占正文过半仍硬拆 */
function shouldSplitLabelFromBody(label: string, body: string): boolean {
  if (!label) return false
  if (isSameLabelAndBody(label, body)) return false
  const normLabel = normalizeLabelBody(label)
  const normBody = normalizeLabelBody(body)
  if (!normLabel || !normBody) return false
  if (normBody.startsWith(normLabel)) return false
  if (normBody.includes(normLabel) && !normBody.startsWith(normLabel)) return false
  if (normLabel.length / normBody.length > 0.5) return false
  return true
}

function splitEffectSemicolonClauses(text: string): Array<{ title: string; body: string }> | null {
  if (/\*\*[^*\n]{2,24}\*\*[：:]/.test(text)) return null
  const parts = text
    .split(/[；;]/)
    .map((s) => stripTopologyTail(s.trim()))
    .filter((s) => s.length >= 4)
  if (parts.length < 2 || !parts.every((p) => p.length <= 48)) return null

  return parts.map((body) => {
    const need = body.match(/^需(.+)/)
    if (need?.[1] && need[1].length <= 24) {
      const title = need[1].trim().replace(/[。．.!！?？；;]+$/, '')
      return { title, body: title }
    }
    const reliability = body.match(/保障([\u4e00-\u9fff]{2,8})[。．.!！?？]?$/)
    if (reliability?.[1]) {
      const title = reliability[1].trim()
      return { title, body: title }
    }
    return { title: '', body }
  })
}

function cleanPptSectionBody(body: string): string {
  let result = cleanListItemBody(body)
  result = result.replace(/^[：:\s]+/, '')
  const wrapped = result.match(/^\*\*([\s\S]+?)\*\*$/)
  if (wrapped) result = wrapped[1].trim()
  result = result
    .replace(/(\S)\*\*([^*；;]{2,40})\*\*[；;]?/g, '$1$2')
    .replace(/\*\*([^*；;]{2,40})\*\*[；;]?/g, '$1')
    .replace(/(\S)\*\*([^*]+)([。]?)$/g, '$1$2$3')
    .replace(/\*\*$/g, '')
    .replace(/^[；;]+/, '')
  if (/[；;]$/.test(result) && !/[。！？!?]$/.test(result)) {
    result = result.replace(/[；;]\s*$/, '。')
  }
  result = result.replace(/([\u4e00-\u9fff]{2,8})\*\*([^*]+)([。]?)$/g, '$1$2$3')
  return result.trim()
}

/** PPT 常见：1、 **业务高可靠** ：正文… */
function splitPptNumberedBoldTitles(text: string): Array<{ title: string; body: string }> | null {
  const pattern = new RegExp(`(?:^|\\s)${NUMBERED_BOLD_TITLE.source}`, 'g')
  const markers = [...text.matchAll(pattern)]
  if (markers.length < 2) return null

  const items: Array<{ title: string; body: string }> = []
  for (let i = 0; i < markers.length; i += 1) {
    const title = cleanSectionTitle(markers[i][2].trim())
    if (!title || title.length < 2) continue
    const start = (markers[i].index ?? 0) + markers[i][0].length
    const end = i + 1 < markers.length ? markers[i + 1].index ?? text.length : text.length
    const body = cleanPptSectionBody(stripTopologyTail(text.slice(start, end).trim()))
    if (body.length >= 4) items.push({ title, body })
  }
  return items.length >= 2 ? items : null
}

function cleanListItemBody(body: string): string {
  return body
    .replace(/^[,，、\s]+/, '')
    // 标题不含句号/分号，避免「网络系统具有很高的安全性。主要体现在：（1）…」被误删前缀
    .replace(/^\*{0,2}([^*\n：:。；]{2,24})\*{0,2}\s*[：:]\s*/, '')
    .replace(/^\d+[、.．]\s*/, '')
    .replace(/\s+\d+[、.．]\s*$/g, '')
    .trim()
}

function splitIconLabel(label: string): { icon: string; title: string } {
  const idx = label.indexOf(' ')
  if (idx < 0) return { icon: label.trim(), title: '' }
  return {
    icon: label.slice(0, idx).trim(),
    title: cleanSectionTitle(label.slice(idx + 1)),
  }
}

/** 仅 emoji/三角符号、无文字标题时，图标应与正文同一行 */
function formatIconBullet(icon: string, body: string): string {
  return `**${icon}** ${body}`
}

function formatSolutionListBody(body: string): string {
  let result = body.trim()
  if (/主要体现在[：:]/.test(result)) {
    result = result.replace(/主要体现在[：:]\s*/g, '主要体现在：\n')
  }
  result = result.replace(/[；;]\s*（(\d+)）/g, '\n（$1）')
  return result.trim()
}

function formatNumberedRequirementItems(
  items: Array<{ title: string; body: string }>,
): string {
  const blocks: string[] = []
  for (const item of items) {
    const num = (item.title || '').trim()
    const rawBody = stripTopologyTail(item.body.trim())
    if (!rawBody) continue
    const headingMatch = rawBody.match(/^([\u4e00-\u9fff]{2,24}[：:])\s*([\s\S]*)$/)
    if (headingMatch && /^\d+$/.test(num)) {
      const sectionTitle = headingMatch[1].replace(/[：:]$/, '')
      const rest = headingMatch[2].trim()
      blocks.push(`#### ${num}、${sectionTitle}`)
      const sub = splitColonLabels(rest)
      if (sub && sub.length >= 1 && !hasStructuredNumberedList(rest, 1)) {
        blocks.push(
          sub
            .map((s) => `- **${s.title}**：${cleanListItemBody(s.body)}`)
            .join('\n\n'),
        )
      } else {
        const subLines = rest
          .split(/\n+/)
          .map((ln) => ln.trim())
          .filter(Boolean)
        if (subLines.length >= 2 && subLines.every((ln) => /^[\u4e00-\u9fff]{2,12}[：:]/.test(ln))) {
          blocks.push(
            subLines
              .map((ln) => {
                const m = ln.match(/^([\u4e00-\u9fff]{2,12}[：:])\s*(.+)$/)
                return m ? `- **${m[1].replace(/[：:]$/, '')}**：${m[2]}` : `- ${ln}`
              })
              .join('\n\n'),
          )
        } else {
          blocks.push(rest)
        }
      }
      continue
    }
    if (/^\d+$/.test(num)) {
      blocks.push(`#### ${num}、${rawBody}`)
    } else {
      blocks.push(formatBulletItems([item], BULLET_ICON))
    }
  }
  return blocks.join('\n\n').trim()
}

function formatBulletItems(
  items: Array<{ title: string; body: string }>,
  defaultIcon = '▸',
  introBody = '',
  options?: { numberedFullBody?: boolean },
): string {
  const blocks: string[] = []
  if (introBody) blocks.push(introBody)

  for (const item of items) {
    const rawBody = stripTopologyTail(item.body.trim())
    const nestedBody = formatTriangleSubBullets(cleanListItemBody(rawBody))
    const body = cleanPptSectionBody(nestedBody)
    if (!body || body.length < 4 || /^[▸▲\s*#:：]+$/.test(body)) continue

    let label: string
    if (/^\d+$/.test(item.title)) {
      const icon = pickIcon(body)
      const strippedBody = cleanListItemBody(body)
      if (options?.numberedFullBody) {
        blocks.push(formatIconBullet(icon, formatSolutionListBody(strippedBody)))
        continue
      }
      const short = inferShortTitle(body)
      if (!short) {
        blocks.push(formatIconBullet(icon, body))
        continue
      }
      label = `${icon} ${short}`
    } else if (item.title) {
      label = `${pickIcon(item.title)} ${item.title}`
    } else {
      const short = inferShortTitle(body)
      const icon = pickIcon(body)
      label = short ? `${icon} ${short}` : icon
    }
    const { icon, title: plainLabel } = splitIconLabel(label)
    const deduped = dedupeTitleFromBody(plainLabel, body).replace(/^[：:\s]+/, '').trim()

    if (!plainLabel) {
      blocks.push(formatIconBullet(icon || defaultIcon, deduped))
      continue
    }
    if (!shouldSplitLabelFromBody(plainLabel, body)) {
      // 前端场景：标题（如「无人值守」）在正文中可能以引号/短句重复出现。
      // 旧逻辑会判定「标题已包含在正文里」而不再拆分展示，导致用户感知为「方案效果丢失标题」。
      // 这里改为始终在 bullet 标题处显示 plainLabel，并将其与 deduped 正文拼接。
      const text = deduped || body.trim()
      blocks.push(
        formatIconBullet(icon || defaultIcon, `**${plainLabel}**：${text}`),
      )
      continue
    }
    if (isSameLabelAndBody(plainLabel, deduped) || isSameLabelAndBody(plainLabel, body)) {
      blocks.push(`**${label}**`)
    } else {
      blocks.push(`**${label}** ${deduped}`)
    }
  }
  return blocks.join('\n\n').trim()
}

function formatSimpleBullets(parts: string[], icon: string): string {
  return parts
    .map((part) => {
      const body = stripTopologyTail(part.trim())
      if (!body) return ''
      const short = inferShortTitle(body)
      const bulletIcon = pickIcon(body)
      const label = short ? `${bulletIcon} ${short}` : bulletIcon
      const deduped = short ? dedupeTitleFromBody(short, body) : body
      if (!short) {
        return formatIconBullet(bulletIcon || icon, deduped)
      }
      if (!shouldSplitLabelFromBody(short, body)) {
        return formatIconBullet(bulletIcon || icon, body.trim())
      }
      if (isSameLabelAndBody(short, deduped)) {
        return `**${label}**`
      }
      return `**${label}** ${deduped}`
    })
    .filter(Boolean)
    .join('\n\n')
}

/** 合并 **Wi-Fi** **+** **IoT** **基础网络** 等连续短标题 */
function mergeConsecutiveBoldHeaders(text: string): string {
  return text.replace(
    /(?:\*\*[^*\n]{1,24}\*\*\s*){2,}(?=[\u4e00-\u9fffA-Za-z0-9（(])/g,
    (block) => {
      const parts = [...block.matchAll(/\*\*([^*\n]+)\*\*/g)]
        .map((m) => m[1].trim())
        .filter((p) => p.length > 0)
      if (parts.length < 2) return block
      const merged = parts.join('').replace(/\s+/g, '')
      if (merged.length < 4) return block
      return `**${merged}**\n\n`
    },
  )
}

function stripTrailingFooter(text: string): string {
  return stripTopologyTail(
    stripPptPollution(
      text
        .replace(/\s+\d{1,2}\s+[\u4e00-\u9fff]{2,20}(?:案例|家居|产业|精选).*$/s, '')
        .replace(/\s+VGA[\u4e00-\u9fff]{0,12}$/s, '')
        .replace(/\s*\d{1,2}\s*[\u4e00-\u9fa5]{0,6}精选案例集[\s.*]*$/s, ''),
    ),
  )
}

/** 已有 **标题** 分块（如医疗 pain_points 抽取） */
function cleanSectionTitle(title: string): string {
  let cleaned = title
    .replace(/^\*+|\*+$/g, '')
    .replace(/^(?:People's|Hospital|reliable)+/gi, '')
    .replace(/^(★\s*)+/, '')
  if (!/全框/.test(cleaned)) {
    cleaned = cleaned.replace(/\d{1,2}$/, '')
  }
  return cleaned.replace(/^[\s:：\-]+/, '').trim()
}

/** **标题** **01** 正文 **标题2** **02** 类医疗案例 */
function splitNumberedBoldSections(text: string): Array<{ title: string; body: string }> | null {
  const markers = [...text.matchAll(/\*\*([^*\n]{2,36})\*\*\s*\*\*(\d{1,2})\*\*\s*/g)]
  if (markers.length < 2) return null

  const items: Array<{ title: string; body: string }> = []
  for (let i = 0; i < markers.length; i += 1) {
    const title = cleanSectionTitle(markers[i][1])
    if (!title || title.length < 2) continue
    const start = (markers[i].index ?? 0) + markers[i][0].length
    const end = i + 1 < markers.length ? markers[i + 1].index ?? text.length : text.length
    const body = stripTopologyTail(text.slice(start, end).trim())
    if (body.length >= 8) items.push({ title, body })
  }
  return items.length >= 2 ? items : null
}

function splitChineseParenNumberedItems(text: string): Array<{ title: string; body: string }> | null {
  const markers = [...text.matchAll(/[（(](\d+)[)）]\s*/g)]
  if (markers.length < 2) return null

  const items: Array<{ title: string; body: string }> = []
  for (let i = 0; i < markers.length; i += 1) {
    const start = (markers[i].index ?? 0) + markers[i][0].length
    const end = i + 1 < markers.length ? markers[i + 1].index ?? text.length : text.length
    const body = stripTopologyTail(text.slice(start, end).trim().replace(/[；;]\s*$/, ''))
    if (body.length >= 8) items.push({ title: markers[i][1], body })
  }
  return items.length >= 2 ? items : null
}

/** **(1) LoRa 无线技术**——正文 / **(4) 标题——**正文 类 PPT 方案优势条 */
const BOLD_PAREN_MARKER = /\*\*\s*[（(]\s*(\d+)\s*[)）]\s*([^*]+?)\s*\*\*/g

function splitBoldParenNumberedBlock(
  text: string,
): { intro: string; items: Array<{ title: string; body: string }> } | null {
  const markers = [...text.matchAll(BOLD_PAREN_MARKER)]
  if (markers.length < 2) return null

  const intro = text.slice(0, markers[0].index ?? 0).trim()
  const items: Array<{ title: string; body: string }> = []
  for (let i = 0; i < markers.length; i += 1) {
    const num = markers[i][1]
    const title = markers[i][2].trim().replace(/[—–-]{1,2}\s*$/, '').replace(/\s+/g, ' ')
    const start = (markers[i].index ?? 0) + markers[i][0].length
    const end = i + 1 < markers.length ? markers[i + 1].index ?? text.length : text.length
    const body = stripTopologyTail(
      text.slice(start, end).trim().replace(/^[—–-：:\s]+/, '').replace(/[；;]\s*$/, ''),
    )
    if (title || body.length >= 4) {
      items.push({ title: title ? `${num}. ${title}` : num, body: body || title })
    }
  }
  return items.length >= 2 ? { intro, items } : null
}

/** 方案效果 PPT 标签：**降本增效** / **Portal认证对接**（标题 2–24 字） */
function splitEffectBoldLabels(text: string): Array<{ title: string; body: string }> | null {
  const pattern = /\*\*([\u4e00-\u9fffA-Za-z·]{2,24})\*\*\s*/g
  const markers = [...text.matchAll(pattern)]
  if (!markers.length) return null

  const items: Array<{ title: string; body: string }> = []
  for (let i = 0; i < markers.length; i += 1) {
    const title = cleanSectionTitle(markers[i][1].trim())
    if (!title || title.length < 2 || /^\d+$/.test(title)) continue
    const start = (markers[i].index ?? 0) + markers[i][0].length
    const end = i + 1 < markers.length ? markers[i + 1].index ?? text.length : text.length
    let body = formatTriangleSubBullets(
      cleanPptSectionBody(stripTrailingFooter(text.slice(start, end).trim())),
    )
    body = body.replace(/^\*\*[\u4e00-\u9fff]{2,8}\*\*\s*/, '').trim()
    if (body.length >= 8 && !/^[▸▲\s*#:：]+$/.test(body)) items.push({ title, body })
  }
  return items.length >= 1 ? items : null
}

function splitBoldSections(text: string): Array<{ title: string; body: string }> | null {
  const markers = [...text.matchAll(/\*\*([^*\n]{2,36})\*\*(?:\s*[，,：:；;])?\s*/g)]
  if (markers.length < 2) return null

  const items: Array<{ title: string; body: string }> = []
  for (let i = 0; i < markers.length; i += 1) {
    const title = cleanSectionTitle(markers[i][1].trim())
    if (!title || title.length < 2) continue
    if (/^(?:ABOUT|Lanzhou|Anning|District)$/i.test(title)) continue
    const start = (markers[i].index ?? 0) + markers[i][0].length
    const end = i + 1 < markers.length ? markers[i + 1].index ?? text.length : text.length
    const body = stripTopologyTail(text.slice(start, end).trim())
    if (body.length >= 4) items.push({ title, body })
  }
  return items.length >= 2 ? items : null
}

function extractLeadingBoldSection(
  text: string,
): { title: string; body: string; rest: string } | null {
  if ((text.match(/\*\*[^*\n]{2,36}\*\*/g) || []).length >= 2) return null
  const match = text.match(/^\*\*([^*\n]{2,48})\*\*(?:\s*[，,：:；;])?\s*([\s\S]*)$/)
  if (!match) return null
  const body = match[2].trim()
  if (body.length < 16) return null
  const splitAt = body.search(/(?<=[。！？!?])\s+(?=采用|通过|搭配|部署|实现|同时)/)
  if (splitAt > 80) {
    return {
      title: match[1].trim(),
      body: body.slice(0, splitAt + 1).trim(),
      rest: body.slice(splitAt + 1).trim(),
    }
  }
  return { title: match[1].trim(), body, rest: '' }
}

function prepareEnrichInput(
  text: string,
  kind: EnrichKind,
  companyName?: string,
): string {
  const cleaned =
    kind === 'requirements'
      ? cleanRequirementsDisplay(text, companyName)
      : kind === 'solution'
        ? cleanSolutionDisplay(text, companyName)
        : cleanEffectDisplay(text, companyName)
  const raw = cleaned || text
  const normalized = normalizeParenNumberedBoundaries(normalizeNumberedListBoundaries(raw))
  return stripTrailingFooter(mergeConsecutiveBoldHeaders(normalized))
}

function splitStarNumberedItems(text: string): Array<{ title: string; body: string }> | null {
  const pattern = /(?:^|\s)\*(\d{1,2})\*\*\s*/g
  const markers = [...text.matchAll(pattern)]
  if (markers.length < 2) return null

  const items: Array<{ title: string; body: string }> = []
  for (let i = 0; i < markers.length; i += 1) {
    const start = (markers[i].index ?? 0) + markers[i][0].length
    const end = i + 1 < markers.length ? markers[i + 1].index ?? text.length : text.length
    const chunk = stripTopologyTail(text.slice(start, end).trim().replace(/[；;]\s*$/, ''))
    if (chunk.length >= 8) items.push({ title: markers[i][1], body: chunk })
  }
  return items.length >= 2 ? items : null
}

function trySplitSolutionBody(body: string): { intro: string; items: Array<{ title: string; body: string }> } | null {
  const cleaned = stripTrailingFooter(normalizeDensePunctuation(body, { preserveLineBreaks: true }))

  const circleNumbered = splitCircleNumberedItems(cleaned)
  if (circleNumbered) return { intro: '', items: circleNumbered }

  const digitLead = splitDigitLeadItems(cleaned)
  if (digitLead) return { intro: '', items: digitLead }

  const starNumbered = splitStarNumberedItems(cleaned)
  if (starNumbered) return { intro: '', items: starNumbered }

  const boldParen = splitBoldParenNumberedBlock(cleaned)
  if (boldParen) return boldParen

  const numbered = splitNumberedItems(cleaned) || splitMergedNumberedItems(cleaned)
  if (numbered) return { intro: '', items: numbered }

  const parenNumbered = splitChineseParenNumberedItems(cleaned)
  if (parenNumbered) return { intro: '', items: parenNumbered }

  const plainTitles = splitPptPlainTitleSections(cleaned)
  if (plainTitles) return { intro: '', items: plainTitles }

  const boldSections = splitBoldSectionItems(cleaned)
  if (boldSections) return { intro: '', items: boldSections }

  const triangle = splitTriangleBulletItems(cleaned)
  if (triangle) return { intro: '', items: triangle }

  const pptBoldTitles = splitPptNumberedBoldTitles(cleaned)
  if (pptBoldTitles) return { intro: '', items: pptBoldTitles }

  const boldNumbered = splitBoldNumberedItems(cleaned)
  if (boldNumbered) return { intro: '', items: boldNumbered }

  const colonLabels = splitColonLabels(cleaned)
  if (colonLabels) return { intro: '', items: colonLabels }

  const paragraphs = splitParagraphBlocks(cleaned)
  if (paragraphs) return { intro: '', items: paragraphs }

  const designSections = splitDesignSections(cleaned)
  if (designSections) {
    const [first, ...rest] = designSections
    if (!first.title) {
      return { intro: '', items: rest.length ? rest : designSections }
    }
    return { intro: '', items: designSections }
  }

  const semicolon = splitSemicolonClauses(cleaned)
  if (semicolon) {
    return {
      intro: '',
      items: semicolon.map((body) => ({ title: '', body })),
    }
  }

  const sentences = splitSentences(cleaned, 2)
  if (sentences) {
    return {
      intro: '',
      items: sentences.map((body) => ({ title: '', body })),
    }
  }

  return null
}

function splitRequirementsIntro(text: string): { intro: string; needs: string } {
  const match = text.match(/(?:\*\*)?(?:客户|用户)需求(?:\*\*)?\s*/)
  if (!match || (match.index ?? 0) < 40) {
    return { intro: '', needs: text }
  }
  const idx = match.index ?? 0
  return {
    intro: text.slice(0, idx).trim(),
    needs: text.slice(idx + match[0].length).trim(),
  }
}

function splitExplicitNeedClauses(text: string): Array<{ title: string; body: string }> | null {
  const parts = text
    .split(/(?<=[。！？!?])\s+(?=需要保证|公司没有|室外|无线|因此需要)/)
    .map((s) => s.trim())
    .filter((s) => s.length >= 10)
  if (parts.length < 2) return null
  return parts.map((body) => ({ title: '', body }))
}

/** MinerU：**1、标题：** 正文 */
function splitBoldWrappedNumberedTitles(text: string): Array<{ title: string; body: string }> | null {
  const pattern = /\*\*(\d+)、([^*\n：:]{2,28})[：:]\*\*\s*/g
  const markers = [...text.matchAll(pattern)]
  if (markers.length < 2) return null

  const items: Array<{ title: string; body: string }> = []
  for (let i = 0; i < markers.length; i += 1) {
    const title = `${markers[i][1]}、${markers[i][2].trim()}`
    const start = (markers[i].index ?? 0) + markers[i][0].length
    const end = i + 1 < markers.length ? markers[i + 1].index ?? text.length : text.length
    const body = stripTopologyTail(text.slice(start, end).trim().replace(/[；;]\s*$/, ''))
    if (body.length >= 4) items.push({ title, body })
  }
  return items.length >= 2 ? items : null
}

/** 「基础网络需求」+ 1、2、3 子条：先按需求分组，再展开编号条目 */
function formatGroupedRequirementSections(text: string): string | null {
  const plain = text.replace(/\*\*([^*\n]+)\*\*/g, '$1').trim()
  if (!/[\u4e00-\u9fff]{2,12}需求/.test(plain)) return null
  const labels = splitRequirementLabels(plain)
  if (!labels || labels.length < 2) return null

  const blocks: string[] = []
  let expanded = false
  for (const section of labels) {
    const inner =
      splitNumberedItems(section.body) ||
      splitMergedNumberedItems(section.body) ||
      splitBoldNumberedItems(section.body)
    blocks.push(`#### ${section.title}`)
    if (inner && inner.length >= 2) {
      blocks.push(formatBulletItems(inner, BULLET_ICON, '', { numberedFullBody: true }))
      expanded = true
    } else if (section.body.trim()) {
      blocks.push(formatSimpleBullets([section.body.trim()], BULLET_ICON))
    }
  }
  if (!expanded) return null
  return blocks.join('\n\n')
}

function enrichRequirementsMarkdown(text: string, companyName?: string): string {
  const normalized = normalizeDensePunctuation(
    normalizeNumberedListBoundaries(prepareEnrichInput(text, 'requirements', companyName)),
    { preserveLineBreaks: true },
  )

  const groupedReq = formatGroupedRequirementSections(normalized)
  if (groupedReq) return groupedReq

  const numberedBold = splitNumberedBoldSections(normalized)
  if (numberedBold) return formatBulletItems(numberedBold)

  const boldSections = splitBoldSections(normalized)
  if (boldSections) return formatBulletItems(boldSections)

  const { needs } = splitRequirementsIntro(normalized)
  const target = needs || normalized

  const formatNeeds = (body: string): string | null => {
    const wrappedNumbered = splitBoldWrappedNumberedTitles(body)
    if (wrappedNumbered) return formatBulletItems(wrappedNumbered)

    const bold = splitBoldNumberedItems(body)
    if (bold) return formatBulletItems(bold)

    const numbered = splitNumberedItems(body) || splitMergedNumberedItems(body)
    if (numbered) return formatNumberedRequirementItems(numbered)

    const introColon = splitIntroColonLabeledRequirements(body)
    if (introColon) return introColon

    const parenNumbered = splitChineseParenNumberedItems(body)
    if (parenNumbered) return formatBulletItems(parenNumbered)

    const reqLabels = splitRequirementLabels(body)
    if (reqLabels) return formatBulletItems(reqLabels)

    const explicit = splitExplicitNeedClauses(body)
    if (explicit) return formatBulletItems(explicit)

    const semicolon = splitSemicolonClauses(body)
    if (semicolon) return formatSimpleBullets(semicolon, BULLET_ICON)

    const colonLabels = splitColonLabels(body)
    if (colonLabels) return formatBulletItems(colonLabels)

    const sentences = splitSentences(body, 2)
    if (sentences) return formatSimpleBullets(sentences, BULLET_ICON)

    return null
  }

  const needsFormatted = formatNeeds(target)
  if (needsFormatted) return needsFormatted

  return normalized
}

function formatSolutionItems(
  items: Array<{ title: string; body: string }>,
  intro = '',
): string {
  const numbered =
    items.length >= 2 && items.every((item) => /^\d+$/.test((item.title || '').trim()))
  return formatBulletItems(items, '▸', intro, numbered ? { numberedFullBody: true } : undefined)
}

function splitSolutionIntroSolutionSections(text: string): string | null {
  const plain = text.replace(/\*\*/g, '').trim()
  const match = plain.match(/^方案简介[：:]\s*([\s\S]+?)\s*解决方案[：:]\s*([\s\S]+)$/)
  if (!match) return null

  const intro = match[1].trim()
  const solutionBody = match[2].trim()
  if (intro.length < 8 || solutionBody.length < 8) return null

  const numbered =
    splitNumberedItems(solutionBody) ||
    splitMergedNumberedItems(solutionBody) ||
    splitStarNumberedItems(solutionBody)
  const solutionFormatted =
    numbered && numbered.length >= 2 ? formatSolutionItems(numbered) : solutionBody

  return `#### 方案简介\n\n${intro}\n\n#### 解决方案\n\n${solutionFormatted}`
}

function enrichSolutionMarkdown(text: string, companyName?: string): string {
  const raw = (text || '').trim()

  const circleRaw = splitCircleNumberedItems(raw)
  if (circleRaw) return formatCircleNumberedItems(circleRaw)

  const digitRaw = splitDigitLeadItems(raw)
  if (digitRaw) return formatCircleNumberedItems(digitRaw)

  const prepared = prepareEnrichInput(text, 'solution', companyName)

  const circleEarly = splitCircleNumberedItems(prepared)
  if (circleEarly) return formatCircleNumberedItems(circleEarly)

  const digitEarly = splitDigitLeadItems(prepared)
  if (digitEarly) return formatCircleNumberedItems(digitEarly)

  const normalized = normalizeDensePunctuation(normalizeNumberedListBoundaries(prepared), {
    preserveLineBreaks: true,
  })

  const circleItems = splitCircleNumberedItems(normalized)
  if (circleItems) return formatCircleNumberedItems(circleItems)

  const digitLeadItems = splitDigitLeadItems(normalized)
  if (digitLeadItems) return formatCircleNumberedItems(digitLeadItems)

  if (/网络结构说明[：:]/.test(normalized) && /方案优势[：:]/.test(normalized)) {
    const sections = splitColonLabels(normalized)
    if (sections && sections.length >= 2) {
      const blocks: string[] = []
      for (const section of sections) {
        if (!/^(?:网络结构说明|方案优势)$/.test(section.title)) continue
        const sectionBody = normalizeNumberedListBoundaries(section.body)
        const inner =
          splitNumberedItems(sectionBody) || splitMergedNumberedItems(sectionBody)
        if (inner && inner.length >= 2) {
          blocks.push(`#### ${section.title}`)
          blocks.push(formatSolutionItems(inner))
        }
      }
      if (blocks.length >= 2) {
        return blocks.join('\n\n')
      }
    }
  }

  const introSolution = splitSolutionIntroSolutionSections(normalized)
  if (introSolution) return introSolution

  const boldSectionsEarly = splitBoldSections(normalized)
  if (boldSectionsEarly) return formatBulletItems(boldSectionsEarly)

  const boldParen = splitBoldParenNumberedBlock(normalized)
  if (boldParen) return formatSolutionItems(boldParen.items, boldParen.intro)

  const plainTitles = splitPptPlainTitleSections(normalized)
  if (plainTitles) return formatSolutionItems(plainTitles)

  const semicolonClauses = splitSemicolonClauses(normalized)
  if (semicolonClauses && semicolonClauses.every((part) => part.length <= 56)) {
    return formatSimpleBullets(semicolonClauses, BULLET_ICON)
  }

  const starNumbered = splitStarNumberedItems(normalized)
  if (starNumbered) return formatSolutionItems(starNumbered)

  const boldNumbered = splitBoldNumberedItems(normalized)
  if (boldNumbered) return formatSolutionItems(boldNumbered)

  if (/[★▲]/.test(normalized) || hasBoldSectionHeaders(normalized)) {
    const boldTriangle = splitBoldSectionItems(normalized)
    if (boldTriangle) return formatSolutionItems(boldTriangle)
  }

  const colonFirst = splitColonLabels(normalized)
  if (colonFirst && colonFirst.length >= 2 && !hasStructuredNumberedList(normalized)) {
    const expanded: Array<{ title: string; body: string }> = []
    for (const section of colonFirst) {
      const inner =
        splitNumberedItems(section.body) || splitMergedNumberedItems(section.body)
      if (inner && inner.length >= 2) {
        expanded.push(...inner)
        continue
      }
      expanded.push(section)
    }
    if (expanded.length >= 2) {
      return formatSolutionItems(expanded)
    }
    return formatSolutionItems(colonFirst)
  }

  const boldTriangle = splitBoldSectionItems(normalized)
  if (boldTriangle) return formatSolutionItems(boldTriangle)

  const { intro, body } = extractLeadingIntro(normalized)
  const splitTarget =
    /(?:网络结构|方案优势|方案设计|解决方案)[：:]/.test(normalized) && splitNumberedItems(normalized)
      ? normalized
      : body || normalized
  const numberedFirst = trySplitSolutionBody(splitTarget)
  if (numberedFirst && numberedFirst.items.length >= 2) {
    return formatSolutionItems(numberedFirst.items, intro || numberedFirst.intro)
  }

  const boldSections = splitBoldSections(normalized)
  if (boldSections) return formatBulletItems(boldSections)

  const leadingBold = extractLeadingBoldSection(normalized)
  if (leadingBold) {
    const items: Array<{ title: string; body: string }> = [
      { title: leadingBold.title, body: leadingBold.body },
    ]
    if (leadingBold.rest) {
      const restParen = splitBoldParenNumberedBlock(leadingBold.rest)
      if (restParen) {
        items.push(...restParen.items)
      } else {
        const restSplit = trySplitSolutionBody(leadingBold.rest)
        if (restSplit) items.push(...restSplit.items)
        else items.push({ title: '', body: leadingBold.rest })
      }
    }
    return formatBulletItems(items)
  }

  const split = trySplitSolutionBody(body)
  if (split) {
    return formatSolutionItems(split.items, intro)
  }

  const whole = trySplitSolutionBody(normalized)
  if (whole) {
    return formatSolutionItems(whole.items)
  }

  return normalized
}

function splitEffectDashBulletLines(text: string): string[] | null {
  const trimmed = (text || '').trim()
  if (!trimmed) return null

  const fromLines = trimmed
    .split(/\n+/)
    .map((line) => line.trim())
    .filter((line) => /^-\s+/.test(line))
    .map((line) => line.replace(/^-\s+/, '').trim())
    .filter((line) => line.length >= 4)
  if (fromLines.length >= 2) return fromLines

  if (/^-\s+/.test(trimmed)) {
    const parts = trimmed
      .replace(/^-\s+/, '')
      .split(/\s+-\s+/)
      .map((part) => part.trim())
      .filter((part) => part.length >= 4)
    if (parts.length >= 2) return parts
  }

  return null
}

/** 清洗后已去掉 `-` 的多行短句（MinerU 方案亮点） */
function splitEffectPlainBulletLines(text: string): string[] | null {
  const lines = (text || '')
    .split(/\n+/)
    .map((line) => line.trim())
    .filter((line) => line.length >= 4)
  if (lines.length < 2) return null
  if (lines.some((line) => line.length > 96 || /^#{1,6}\s/.test(line))) return null
  if (lines.some((line) => /\*\*方案价值\*\*/.test(line))) return null
  const clauses = lines.filter((line) => line.length <= 80)
  return clauses.length >= 2 ? clauses : null
}

function splitEffectBulletLinesLoose(text: string): string[] | null {
  return splitEffectDashBulletLines(text) || splitEffectPlainBulletLines(text)
}

/** MinerU 方案亮点：首条作小标题，其余分行图标列表 */
function formatEffectHighlightBulletList(bullets: string[]): string {
  if (bullets.length === 1) {
    return formatIconBullet(pickIcon(bullets[0]), bullets[0])
  }
  const [first, ...rest] = bullets
  const intro = formatIconBullet(pickIcon(first), `**${first}**`)
  const subs = formatBulletItems(
    rest.map((body) => ({ title: '', body })),
    BULLET_ICON,
    '',
    { numberedFullBody: true },
  )
  return subs ? `${intro}\n\n${subs}` : intro
}

function enrichEffectSubBlock(text: string, companyName?: string): string {
  const rawBullets = splitEffectBulletLinesLoose(text)
  if (rawBullets) {
    return formatEffectHighlightBulletList(rawBullets)
  }

  const prepared = prepareEnrichInput(text, 'effect', companyName)
  const preparedBullets = splitEffectBulletLinesLoose(prepared)
  if (preparedBullets) {
    return formatEffectHighlightBulletList(preparedBullets)
  }

  const normalized = normalizeDensePunctuation(prepared, {
    preserveLineBreaks: /^\s*-\s+/m.test(prepared) || splitEffectPlainBulletLines(prepared) !== null,
  })
  const valueSections =
    splitBoldSectionItems(normalized) ||
    ((normalized.match(/\*\*[^*\n]{2,24}\*\*[：:]/g) || []).length >= 2
      ? splitBoldSections(normalized)
      : null)
  if (valueSections?.length) {
    return formatBulletItems(valueSections, BULLET_ICON)
  }

  const semEffect = splitEffectSemicolonClauses(normalized)
  if (semEffect) return formatBulletItems(semEffect, BULLET_ICON, '', { numberedFullBody: true })

  const effectLabels = splitEffectBoldLabels(normalized)
  if (effectLabels) return formatBulletItems(effectLabels, BULLET_ICON)

  const recoveredDashBullets = splitEffectBulletLinesLoose(normalized)
  if (recoveredDashBullets) {
    return formatEffectHighlightBulletList(recoveredDashBullets)
  }

  const boldSections = splitBoldSections(normalized)
  if (boldSections) return formatBulletItems(boldSections, BULLET_ICON)

  const split = trySplitSolutionBody(normalized)
  if (split) {
    const items = split.items.filter((item) => {
      const title = (item.title || '').trim()
      if (title === '方案' || title === '方案中') return false
      if (item.body.includes('**') && /\*\*[\u4e00-\u9fff]{2,8}\*\*/.test(item.body)) return false
      return true
    })
    if (items.length) {
      return formatBulletItems(
        items.map((item) => ({ ...item, title: item.title || '' })),
        BULLET_ICON,
        split.intro,
        { numberedFullBody: true },
      )
    }
  }

  return normalized.replace(/\*\*([\u4e00-\u9fff]{2,8})\*\*/g, `**${BULLET_ICON} $1**`)
}

function splitEffectHighlightValueBlocks(text: string): string | null {
  if (!/\*\*方案亮点\s*\*\*|\*\*方案价值\s*\*\*/.test(text)) return null
  const blocks: string[] = []
  const highlights = text.match(/\*\*方案亮点\s*\*\*\s*([\s\S]*?)(?=\*\*方案价值\s*\*\*|$)/)
  const value = text.match(/\*\*方案价值\s*\*\*\s*([\s\S]+)/)
  if (highlights?.[1]?.trim()) {
    const highlightRaw = highlights[1].trim()
    const bullets = splitEffectBulletLinesLoose(highlightRaw)
    const highlightBody = bullets
      ? formatEffectHighlightBulletList(bullets)
      : enrichEffectSubBlock(highlightRaw)
    blocks.push(
      value?.[1]?.trim()
        ? `#### 方案亮点\n\n${highlightBody}`
        : highlightBody,
    )
  }
  if (value?.[1]?.trim()) {
    const valueBody = enrichEffectSubBlock(value[1].trim())
    blocks.push(
      highlights?.[1]?.trim()
        ? `#### 方案价值\n\n${valueBody}`
        : valueBody,
    )
  }
  if (!blocks.length) return null
  return blocks.join('\n\n')
}

function enrichEffectMarkdown(text: string, companyName?: string): string {
  const prepared = prepareEnrichInput(text, 'effect', companyName)
  const normalized = normalizeDensePunctuation(
    normalizeNumberedListBoundaries(prepared),
    {
      preserveLineBreaks:
        /\*\*方案亮点\s*\*\*/.test(prepared) ||
        /^\s*-\s+/m.test(prepared) ||
        hasStructuredNumberedList(prepared),
    },
  )
  const highlightValue = splitEffectHighlightValueBlocks(normalized)
  if (highlightValue) return highlightValue
  return enrichEffectSubBlock(normalized, companyName)
}

function stripEnrichedBodyArtifacts(text: string): string {
  return text
    .split('\n\n')
    .map((block) => {
      const trimmed = block.trim()
      if (!trimmed) return ''
      if (/^#{1,6}\s/.test(trimmed)) return trimmed
      if (/^\*\*[^\n*]+\*\*$/.test(trimmed)) return trimmed
      return trimmed
        .replace(/([。．！？!?；;])\s*#{1,6}\s*/g, '$1 ')
        .replace(/\s+#{1,6}\s*$/g, '')
        .replace(/^(?![*\s])([^\n*]{2,120})\*\*\s*$/gm, '$1')
        .replace(/([^\n*]{2,120})\*\*\s*(?=[。．！？!?；;])/g, '$1')
    })
    .filter(Boolean)
    .join('\n\n')
    .trim()
}

/** 将客户需求 / 方案介绍 / 方案效果转为带图标分点的可读 Markdown */
export function enrichReadableMarkdown(
  content: string | null | undefined,
  kind: EnrichKind,
  companyName?: string,
): string {
  const text = (content || '').trim()
  if (!text) return ''

  let enriched: string
  switch (kind) {
    case 'requirements':
      enriched = enrichRequirementsMarkdown(text, companyName)
      break
    case 'solution':
      enriched = enrichSolutionMarkdown(text, companyName)
      break
    case 'effect':
      enriched = enrichEffectMarkdown(text, companyName)
      break
    default:
      enriched = text
  }
  return stripEnrichedBodyArtifacts(enriched)
}
