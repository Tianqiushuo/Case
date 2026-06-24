/** 案例正文 Markdown 预处理 — 修复缺少换行导致的排版错乱。 */

function normalizeSimilarity(text: string): string {
  return text.replace(/\s+/g, '')
}

/** 客户简介是否达到展示阈值（与 CaseDrawer 一致） */
export function shouldShowCustomerIntro(
  projectBackground: string | null | undefined,
  summary: string | null | undefined,
  companyName?: string,
): boolean {
  const raw = projectBackground || summary || ''
  const text = (companyName ? cleanIntroDisplay(raw, companyName) : raw).replace(/[*#_\s]/g, '')
  // 机关/学校等简介常不足 100 字，但仍为完整有效段落（如昆都仑教育局约 86 字）
  return text.length >= 40
}

export function isDuplicateContent(left: string, right: string): boolean {
  const normLeft = normalizeSimilarity(left)
  const normRight = normalizeSimilarity(right)
  if (!normLeft || !normRight) return false
  if (normLeft === normRight) return true
  const shorter = normLeft.length <= normRight.length ? normLeft : normRight
  const longer = normLeft.length <= normRight.length ? normRight : normLeft
  return shorter.length >= 40 && longer.includes(shorter)
}

/** 去掉正文开头连续重复的机构名（PPT 抽取双粘） */
function dedupeAdjacentOrgName(text: string): string {
  return text.replace(
    /^([\u4e00-\u9fff（）()·A-Za-z0-9]{6,56}(?:有限责任公司|股份有限公司|有限公司|卷烟厂|医院|中心|局|馆)?)\s+\1\s*/,
    '$1 ',
  )
}

export function dedupeRepeatedBlock(content: string): string {
  const text = content.trim()
  if (text.length < 60) return text

  const mid = Math.floor(text.length / 2)
  for (let pivot = Math.max(24, mid - 20); pivot <= Math.min(text.length - 24, mid + 20); pivot += 1) {
    const left = normalizeSimilarity(text.slice(0, pivot))
    const right = normalizeSimilarity(text.slice(pivot))
    if (left.length >= 28 && left === right) return text.slice(0, pivot).trim()
  }

  const anchor = normalizeSimilarity(text.slice(0, 60))
  if (anchor.length < 24) return text

  const searchFrom = Math.max(Math.floor(text.length / 3), 40)
  for (let index = searchFrom; index < text.length - 40; index += 1) {
    const candidate = normalizeSimilarity(text.slice(index, index + 60))
    if (candidate.length >= 24 && candidate.slice(0, 24) === anchor.slice(0, 24)) {
      return text.slice(0, index).trim()
    }
  }
  return text
}

/** PPT/Word 私有区 bullet 等异常符号 → Markdown 列表项 */
export function normalizeBulletChars(text: string): string {
  return text
    .replace(/[\uF0B7\uF0A7\uF076\uF06C\u2022\u25CF\u25AA\u25A0\uF0D8\uF0FC\uFFFD]/g, '\n- ')
    .replace(/\*\*([\uF0B7\uF0A7\uF076\uF06C\u2022])/g, '\n- **')
    .replace(/\*\*\s*\n-\s*/g, '\n\n- **')
    .replace(/\n{3,}- /g, '\n\n- ')
    .trim()
}

const TOPOLOGY_DIAGRAM_LABELS = [
  '核心交换机',
  '汇聚交换机',
  '接入交换机',
  '吸顶AP',
  '室外AP',
  '高密AP',
  'POE交换机',
  '出口路由',
  '防火墙',
  '网络控制器',
]

function stripHtmlTopologyPlaceholders(text: string): string {
  return text
    .replace(/<s>[^<]*<\/s>/gi, '')
    .replace(/<[^>]+>/g, '')
    .replace(/_{3,}/g, '')
    .replace(/\s*--\s*/g, ' ')
    .replace(/\s{2,}/g, ' ')
    .trim()
}

function topologyLabelHits(text: string): number {
  return TOPOLOGY_DIAGRAM_LABELS.filter((lbl) => text.includes(lbl)).length
}

export function stripTopologyDiagramText(content: string): string {
  let body = stripHtmlTopologyPlaceholders(content.trim())
  if (!body) return ''
  const hits = topologyLabelHits(body.slice(0, 220))
  const bold = body.match(/\*\*[^*]{2,24}\*\*\s*[\u4e00-\u9fff]/)
  if (bold && bold.index != null && bold.index > 0) {
    const prefix = body.slice(0, bold.index)
    if (
      topologyLabelHits(prefix) >= 2 ||
      (hits >= 3 && !/[。；;!?！？]/.test(prefix.slice(0, 120)))
    ) {
      body = body.slice(bold.index).trim()
    }
  } else if (hits >= 4 && !/[。；;!?！？]/.test(body.slice(0, 160))) {
    return ''
  }
  return body
}

export function isInvalidSolutionContent(content: string): boolean {
  const text = stripTopologyDiagramText(stripSeeOriginalReferences(content))
  if (!text || text.length < 20) return true
  if (/^[\d\s.．,，;；]+$/.test(text)) return true
  if (/^\d+\s+\d+$/.test(text)) return true
  if (PLACEHOLDER_REQUIREMENTS.test(text) || text === '建设背景' || text === '**') return true
  if (/见原文|见正文|详见原文/.test(text)) return true
  if (topologyLabelHits(text) >= 4 && !/[\u4e00-\u9fff]{8,}[。；;]/.test(text)) return true
  return false
}

const COMPANY_SUFFIX = '(?:股份有限公司|有限公司|有限责任公司|分公司|集团)'
const CHINESE_PHRASE = '[\\u4e00-\\u9fa5（）()·A-Za-z0-9]{2,40}'
/** 页码：避免把 800m³ 里的 80、正文里的 35公里 当成页脚 */
const PAGE_NUM = '(?<![0-9０-９])(?:0?[1-9]|[1-9][0-9])(?![0-9０-９])'
/** 页码后紧跟「家/个」多为网点枚举（3家分行），勿当 PPT 页脚剔除 */
const PAGE_NUM_NOT_ENUM = `${PAGE_NUM}(?![家个])`
const PPT_FOOTER_PHRASE = '(?:行业)?案例(?:集)?|页脚|第\\s*页'
/** 句末标点；ASCII/全角句点仅在小数以外视为页脚分界（避免 8.9万 → 8.） */
const PUNCT_BEFORE_FOOTER = '[。；;!！?？％%,、]|(?<!\\d)[．.](?!\\d)'

/** 单行是否仅为 PPT 页脚（页码 + 分类标题 [+ 公司名]） */
function isPptFooterLine(line: string, companyName?: string): boolean {
  const text = line.trim()
  if (!text) return false
  if (companyName && (text === companyName || text === `**${companyName}**`)) return true
  if (new RegExp(`^${PAGE_NUM}\\s*${CHINESE_PHRASE}(?:\\s+${CHINESE_PHRASE})?\\s*$`).test(text)) return true
  if (new RegExp(`^\\*\\*${PAGE_NUM}\\s*${CHINESE_PHRASE}(?:\\s+${CHINESE_PHRASE})?\\*\\*\\s*$`).test(text)) return true
  if (new RegExp(`^${PAGE_NUM}\\s*${CHINESE_PHRASE}\\s+${COMPANY_SUFFIX}\\s*$`).test(text)) return true
  return false
}

/** 去掉独立成行的 PPT 页脚行 */
function filterFooterLines(text: string, companyName?: string): string {
  return text
    .split('\n')
    .filter((line) => !isPptFooterLine(line, companyName))
    .join('\n')
    .trim()
}

function buildTailPatterns(companyName?: string, endOnly = true): RegExp[] {
  const end = endOnly ? '$' : ''
  const flags = endOnly ? '' : 'g'
  const patterns: RegExp[] = [
    new RegExp(
      `\\s+\\d{1,2}\\s+\\*\\*[^*]+\\*\\*(?:\\s+\\*\\*[^*]+\\*\\*)?(?!\\s*[：:])\\s*${end}`,
      flags || 's',
    ),
    new RegExp(`\\s*\\*\\*${PAGE_NUM}\\s*[^*]{2,40}\\*\\*(?:\\s+\\*\\*[^*]+\\*\\*)?\\s*${end}`, flags || 's'),
    new RegExp(`(?<=${PUNCT_BEFORE_FOOTER})\\s*\\*\\*${PAGE_NUM}\\s*[^*]{2,40}\\*\\*\\s*${end}`, flags),
    new RegExp(
      `[\\s\\n]+${PAGE_NUM_NOT_ENUM}\\s*${CHINESE_PHRASE}\\s+${CHINESE_PHRASE}${COMPANY_SUFFIX}?\\s*${end}`,
      flags,
    ),
    new RegExp(`[\\s\\n]+${PAGE_NUM_NOT_ENUM}\\s*${CHINESE_PHRASE}\\s+${COMPANY_SUFFIX}\\s*${end}`, flags),
    new RegExp(
      `(?<=${PUNCT_BEFORE_FOOTER})\\s*${PAGE_NUM_NOT_ENUM}\\s+${CHINESE_PHRASE}(?:\\s+${CHINESE_PHRASE})?\\s*${end}`,
      flags,
    ),
    new RegExp(`[\\s\\n]+${PAGE_NUM_NOT_ENUM}\\s*${PPT_FOOTER_PHRASE}\\s*${end}`, flags),
    new RegExp(
      `\\s*(?:0[1-9]|1[0-9])\\s+[\\u4e00-\\u9fa5]+(?:行业)?案例(?:\\s+(?:0[1-9]|1[0-9])\\s+[\\u4e00-\\u9fa5]+(?:行业)?案例)*\\s*${end}`,
      flags,
    ),
    new RegExp(`\\s*#\\s*\\d+\\s*\\*\\*[\\u4e00-\\u9fa5]+案例\\*\\*\\s*${end}`, flags || 's'),
    // Do not treat numbered list continuations (e.g. "； 2、") as PPT page tails.
    new RegExp(`[;；]\\s*\\d{1,2}(?![、.．])\\s*${end}`, flags),
  ]

  if (companyName && companyName.length >= 4) {
    const escaped = companyName.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    patterns.unshift(
      new RegExp(
        `(?<=${PUNCT_BEFORE_FOOTER})\\s*${PAGE_NUM_NOT_ENUM}\\s+${CHINESE_PHRASE}\\s+${escaped}\\s*${end}`,
        flags,
      ),
      new RegExp(`[\\s\\n]+${PAGE_NUM_NOT_ENUM}\\s*${CHINESE_PHRASE}\\s+${escaped}\\s*${end}`, flags),
      new RegExp(`(?<=${PUNCT_BEFORE_FOOTER})\\s*${escaped}\\s*${end}`, flags),
      new RegExp(`[\\s\\n]+${escaped}\\s*${end}`, flags),
      new RegExp(`\\s+${escaped}\\s*${end}`, flags),
    )
  }

  return patterns
}

function applyTailPatterns(text: string, patterns: RegExp[]): string {
  let result = text
  let changed = true
  while (changed) {
    changed = false
    for (const pattern of patterns) {
      const next = pattern.global
        ? result.replace(pattern, '')
        : result.replace(pattern, '').trimEnd()
      if (next !== result) {
        result = next
        changed = true
      }
    }
  }
  return result
}

/** 去掉行内/段末 PPT 页脚（列表项末尾常见） */
function stripInlinePptFooters(text: string, companyName?: string): string {
  return applyTailPatterns(text, buildTailPatterns(companyName, false))
}

/** 去掉 PPT 页脚残留：页码 + 案例分类标题、重复公司名等 */
export function stripPptTailArtifacts(text: string, companyName?: string): string {
  let result = text.trim()
  if (!result) return ''

  result = stripInlinePptFooters(result, companyName)
  result = result
    .split('\n')
    .map((line) => applyTailPatterns(line, buildTailPatterns(companyName, true)))
    .join('\n')
  result = applyTailPatterns(result, buildTailPatterns(companyName, true))

  return filterFooterLines(result, companyName)
}

/** 去掉方案效果等正文中的 PPT 解析残留 */
const IPSIP_EFFECT_FOOTER_RE =
  /构建全联接的未来|信锐IPSIP已成为[^。]*共同选择|信锐标杆\|[^\n*]+|\n[^\n]{2,12}生物研究所\s*$/g

function isIpsipFooterEffect(text: string): boolean {
  if (!text) return false
  if (/极速告警|可视化运维|告警|运维|监测/.test(text)) return false
  return /构建全联接的未来|信锐IPSIP已成为|信锐标杆\|/.test(text)
}

/** 纯文本展示：去掉 Markdown 加粗/标题，避免列表露出 ** */
export function stripMarkdownForPlainText(text: string): string {
  return text
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/\*\*/g, '')
    .replace(/^#{1,6}\s+/gm, '')
    .trim()
}

const TOPOLOGY_NAME_PREFIX_RE =
  /^(?:控制器管理隧道|网络控制器方案拓扑|用户背景网络控制器方案拓扑|用户背景方案拓扑|方案拓扑|用户背景|审计数据中心|服务器群|上网行为管理|防火墙域|无线审计数据中心)+/

const SUFFIX_ONLY_COMPANY_NAME_RE = /^(?:股份有限公司|有限责任公司|有限公司|集团有限公司)$/

const INTRO_CUSTOMER_NAME_RE =
  /^[\u4e00-\u9fff（）()·\-]{4,56}(?:股份有限公司|有限责任公司|有限公司|农村商业银行|商业银行|银行)/

export function extractCustomerNameFromIntro(text: string | null | undefined): string {
  const body = (text || '').replace(/\s+/g, '')
  const match = body.match(INTRO_CUSTOMER_NAME_RE)
  if (!match?.[0] || SUFFIX_ONLY_COMPANY_NAME_RE.test(match[0])) return ''
  return match[0]
}

const INTERNAL_CASE_TAG_RE = /^【案例[-—][^】]+】\s*/

export function sanitizeCustomerDisplayName(name: string | null | undefined): string {
  let n = (name || '').trim().replace(/^\*+|\*+$/g, '')
  if (!n) return ''
  n = n.replace(INTERNAL_CASE_TAG_RE, '').trim()
  n = n
    .replace(/^(?:官僚资\s*本经营的|官僚资本经营的|资本经营的|本经营的)/, '')
    .replace(/^\*\*案例介绍\*\*/, '')
    .replace(/^案例介绍[|｜\s]+/, '')
    .trim()
  if (SUFFIX_ONLY_COMPANY_NAME_RE.test(n)) return ''
  let prev = ''
  while (n && n !== prev) {
    prev = n
    n = n.replace(TOPOLOGY_NAME_PREFIX_RE, '').trim()
  }
  const embedded = n.match(
    /[\u4e00-\u9fff（）()·\-]{4,48}(?:股份有限公司|有限责任公司|有限公司[\u4e00-\u9fff]{0,12}(?:分公司|分行|支行)|有限公司|银行[\u4e00-\u9fff]{0,16}(?:分行|支行))/,
  )
  if (embedded?.[0] && embedded[0].length >= 8) {
    n = embedded[0]
  }
  return n || (name || '').trim()
}

const CASE_INTRO_MARKER =
  /\*\*(?:案例介绍|解决方案及价值|方案设计及价值)[^*]*\*\*|\*\*案例介绍\|[^*]+\*\*/g
const PPT_EFFECT_SLOGAN = /制造选信锐\s*安全有智慧|装\s*备\s*制\s*造/g

function stripCaseIntroPollution(text: string): string {
  let body = text.replace(CASE_INTRO_MARKER, '').trim()
  const cut = body.search(/\*\*(?:解决方案及价值|方案设计及价值)\*\*/)
  if (cut > 40) body = body.slice(0, cut).trim()
  return body
}

function isForeignCustomerContent(text: string, companyName?: string): boolean {
  const body = text.trim()
  const name = sanitizeCustomerDisplayName(companyName)
  if (!body || !name || body.length < 24) return false
  const head = body.slice(0, 320)
  const pairs: Array<[RegExp, RegExp]> = [
    [/雄韬|电源科技/, /喜茶/],
    [/北京大学深圳医院|北大深圳/, /康宁医院/],
    [/墨库|英维克|嘉立创|光峰|神牛|友联船厂/, /喜茶/],
  ]
  for (const [customerPat, foreignPat] of pairs) {
    if (customerPat.test(name) && foreignPat.test(head)) {
      const key = name.replace(/[\s|｜]/g, '').slice(0, 8)
      if (!head.includes(key)) return true
    }
  }
  const nameCompact = name.replace(/[\s（）()]/g, '')
  for (const school of ['郑州外国语中学', '郑州市第六十四中学', '郑州市第六十三中学']) {
    if (text.includes(school) && !name.includes(school) && !nameCompact.includes(school.replace('市', ''))) {
      return true
    }
  }
  return false
}

function stripForeignSchoolIntroBlocks(text: string, companyName?: string): string {
  const name = sanitizeCustomerDisplayName(companyName)
  if (!text || !name) return text
  const nameCompact = name.replace(/[\s（）()]/g, '')
  const pattern =
    /\*\*([\u4e00-\u9fff]{2,40}(?:中学|学校|学院|大学|师范|职院|技校|高职|高专|实验))\*\*\s*\*\*客户介绍[：:]\*\*/g
  let cut = text.length
  let match: RegExpExecArray | null
  while ((match = pattern.exec(text)) !== null) {
    if (match.index <= 24) continue
    const found = match[1].replace(/[\s（）()]/g, '')
    if (!nameCompact.includes(found) && !found.includes(nameCompact) && !name.includes(match[1])) {
      cut = Math.min(cut, match.index)
    }
  }
  return cut < text.length ? text.slice(0, cut).trim() : text
}

function stripNextCaseBlock(text: string, companyName?: string): string {
  let body = stripForeignSchoolIntroBlocks(text, companyName)
  const name = sanitizeCustomerDisplayName(companyName)
  if (!body || !name) return body
  const pattern =
    /\*\*([^*]{4,40}(?:医院|有限公司|股份有限公司))\*\*\s*\*\*(?:项目背景|需求分析)\*\*/g
  let match: RegExpExecArray | null
  while ((match = pattern.exec(body)) !== null) {
    const found = match[1]
    if (match.index > 80 && !name.includes(found) && !found.includes(name)) {
      return body.slice(0, match.index).trim()
    }
  }
  const dash = body.search(
    /-\s*\*\*[^*]{4,40}(?:医院|有限公司)\*\*\s*\*\*(?:项目背景|需求分析)\*\*/,
  )
  if (dash > 80) {
    const found = body.slice(dash).match(/\*\*([^*]+)\*\*/)
    if (found && !name.includes(found[1])) return body.slice(0, dash).trim()
  }
  return body
}

function extractProjectRequirements(text: string, companyName?: string): string {
  let body = stripCaseIntroPollution(text)
  if (!body || isForeignCustomerContent(body, companyName)) return ''
  for (const marker of ['项目需求', '需求分析']) {
    const idx = body.search(new RegExp(`(?:^|\\s)${marker}\\s*`))
    if (idx >= 20) {
      const chunk = body.slice(idx).replace(new RegExp(`^\\s*${marker}\\s*`), '').trim()
      if (chunk.length >= 12) return chunk
    }
  }
  return body
}

/** PPT 页码/下一案例页眉：句末 **04**、**04** **中共天津市委党校** 等 */
function stripPptPageMarkerTail(text: string): string {
  return text
    .replace(/\s*\*\*0?\d{1,2}\*\*\s*(?:\*\*[^*]{2,40}\*\*)?\s*$/g, '')
    .replace(/\s+\*\*\s*$/g, '')
    .replace(/\s+\*\s*$/g, '')
    .trim()
}

/** 句末/段末符号冗余：页码 **04**、孤立 *、不成对 **、连续顿号（对齐 API strip_trailing_symbol_artifacts） */
function stripTrailingSymbolArtifacts(text: string): string {
  let body = text.trim()
  if (!body) return ''
  for (let i = 0; i < 4; i++) {
    const prev = body
    body = body
      .replace(/\s*\*\*0?\d{1,2}\*\*\s*(?:\*\*[^*]{2,40}\*\*)?/g, '')
      .replace(/(?:\s+\d{1,2})+\s*$/g, '')
      .replace(/\s*#{1,6}\s*$/g, '')
      .replace(/\s*\*\d{1,2}\*\*\s*$/g, '')
    body = stripPptPageMarkerTail(body)
    const starPairs = (body.match(/\*\*/g) || []).length
    if (starPairs % 2 === 1) {
      body = body.replace(/\*\*([^*\n]{1,32})$/, '$1').trim()
      if ((body.match(/\*\*/g) || []).length % 2 === 1) {
        body = body.replace(/\*+$/, '').trim()
      }
    }
    if (body === prev) break
  }
  return normalizePunctuationRedundancy(body)
}

/** pain_points 混入需求编号 + 方案设计（PPT 单页误灌） */
function isMixedRequirementsAndSolutionInEffect(text: string): boolean {
  const numbered = (text.match(/\*\*\d+\.\s/g) || []).length
  return numbered >= 3 && /方案设计|优体验|极安全|智运维/.test(text)
}

/** 去掉句末/段末孤立的 ###、** 等 Markdown 残符 */
function stripOrphanMarkdownSymbols(text: string): string {
  return stripPptPageMarkerTail(
    text
      .replace(/([。．！？!?；;])\s*#{1,6}\s*/g, '$1 ')
      .replace(/\s+#{1,6}\s+/g, ' ')
      .replace(/\s*#{1,6}\s*$/g, '')
      .replace(/^(?![*\s])([^\n*]{2,80})\*\*\s*$/gm, '$1')
      .replace(/([^\n*]{2,80})\*\*\s*(?=[。．！？!?；;])/g, '$1')
      .replace(/\s{2,}/g, ' '),
  )
}

/** 截断混入的解决方案段、页眉级 ### 与 HTML 残留 */
function stripPptMarkdownDebris(text: string): string {
  let body = text
    .replace(/<s>[^<]*<\/s>/gi, '')
    .replace(/<\/?(?:strong|em|b|i|u)[^>]*>/gi, '')
    .replace(/<[^>]+>/g, '')
    .replace(/\s*#{1,6}\s*(?=\*\*|\s*$)/g, ' ')
    .replace(/\s*#{1,6}\s*$/g, '')
    .trim()
  const solutionCut = body.search(/\s*#{1,6}\s*\*\*解决方案\*\*|\s+\*\*解决方案\*\*/)
  if (solutionCut > 40) body = body.slice(0, solutionCut).trim()
  return stripOrphanMarkdownSymbols(body)
}

function stripTrailingTopologyLabelRun(text: string): string {
  const match = text.match(
    /([。．])\s*((?:核心交换机|网络控制器|汇聚交换机|吸顶AP|室外AP|高密AP|POE交换机|无线AP)\s*)+.*$/s,
  )
  if (!match || (match.index ?? 0) < 40) return text
  const tail = match[0].slice(1)
  if (topologyLabelHits(tail) >= 2) {
    return text.slice(0, (match.index ?? 0) + 1).trim()
  }
  return text
}

export function cleanEffectDisplay(
  content: string | null | undefined,
  companyName?: string,
): string {
  const raw = (content || '').trim()
  if (!raw) return ''
  if (isMixedRequirementsAndSolutionInEffect(raw)) return ''
  const structuredEffect =
    /\*\*方案亮点\s*\*\*/.test(raw) && /\*\*方案价值\s*\*\*/.test(raw)
  if (structuredEffect) {
    let text = raw
      .replace(/<s>[^<]*<\/s>/gi, '')
      .replace(/<[^>]+>/g, '')
      .trim()
    if (!text) return ''
    if (isIpsipFooterEffect(text)) return ''
    text = text.replace(IPSIP_EFFECT_FOOTER_RE, '').trim()
    text = stripInlinePptFooters(text, companyName)
    text = stripPptTailArtifacts(text, companyName)
    text = stripSecretProductContent(text)
    return stripTrailingSymbolArtifacts(text).replace(/\n{3,}/g, '\n\n').trim()
  }

  let text = stripPptMarkdownDebris(sanitizeDisplayText(content, companyName))
  if (!text) return ''
  const designCut = text.search(/\s*#{0,6}\s*\*{0,2}方案设计\*{0,2}/)
  if (designCut > 40) text = text.slice(0, designCut).trim()
  if (!text) return ''
  if (isIpsipFooterEffect(text)) return ''
  text = text.replace(IPSIP_EFFECT_FOOTER_RE, '').trim()
  text = text.replace(PPT_EFFECT_SLOGAN, '').replace(/\*\*([1-9])\*\*/g, '$1').trim()
  text = text.replace(/制造选信锐\s*安全有智慧/g, '').trim()
  text = text.replace(/装\s*备\s*制\s*造/g, '').trim()
  text = stripInlinePptFooters(text, companyName)
  text = stripPptTailArtifacts(text, companyName)
  text = preserveLineLeadNumberedItems(text)
  text = normalizeNumberedListBoundaries(text)
  text = normalizeParenNumberedBoundaries(text)
  return stripSecretProductContent(stripTrailingSymbolArtifacts(stripPptPollution(text, companyName)))
}

/** 去除正文中的产品清单、设备型号（商业秘密，禁止展示） */
const PRODUCT_SECTION_HEADER_RE =
  /(?:#{1,4}\s*)?\*{0,2}(?:涉及产品|主要产品|产品清单|产品与订单|设备选型|产品配置|部署设备|核心设备|选用设备|产品型号|设备清单|建设清单|型号明细|产品线聚类)\*{0,2}[：:\s【\[<][\s\S]*$/i

const PRODUCT_MODEL_TOKEN_RE =
  /(?:NAP-\d[\w\-()（）海外]*|NAC-\d+[\w\-]*|RS\d{3,4}[\w\-()（）]*|XS\d{4}[\w\-]*|SIC-[\w\-]+|SI-DAS-[\w\-]+|S\d{3,4}X?\([^)]+\)|CAP-\d+|EAP-\d+|RRU-\d+|SW\d{4}|S7\d{3}[\w\-]*)/gi

const PRODUCT_LIST_TAIL_RE =
  /(?:\*\*)?产品清单(?:\*\*)?[：:\s【\[][\s\S]*$|(?:见原文方案段\s*)?(?:#{1,4}\s*)?\*{0,2}产品与订单[^*\n]*(?:\*\*)?[\s\S]*$|\*\*设备总台数\*\*[\s\S]*$|\s*【管理平台】[\s\S]*$/i

const ARCHIVAL_META_MARKER_RE =
  /(?:^|[\s\-—#])(?:\*\*)?(?:序号|来源合集|源文件|工商信息|业界知名度|设备台数|建设时间)(?:\*\*)?[：:【\]]|inbox\/[^/\s]+\/|\{'tags':\s*\[/g

export function isArchivalMetadataBlob(content: string | null | undefined): boolean {
  const body = (content || '').trim()
  if (!body) return false
  const markers = body.match(ARCHIVAL_META_MARKER_RE)
  if ((markers?.length || 0) >= 2) return true
  if (markers && /(?:来源合集|源文件|序号)/.test(body)) return true
  if (body.startsWith('# ') && body.includes('**序号**')) return true
  return false
}

export function stripArchivalMetadataBlob(content: string | null | undefined): string {
  const body = (content || '').trim()
  if (!body || !isArchivalMetadataBlob(body)) return body
  const sceneMatch = body.match(/##\s*项目场景\s*(.+?)(?=\n##|$)/s)
  if (sceneMatch?.[1]) {
    const scene = sceneMatch[1].trim()
    if (scene && !isArchivalMetadataBlob(scene)) return scene
  }
  return ''
}

export function stripSecretProductContent(content: string | null | undefined): string {
  let text = (content || '').trim()
  if (!text) return ''
  const structuredEffect =
    /\*\*方案亮点\s*\*\*/.test(text) && /\*\*方案价值\s*\*\*/.test(text)
  text = text.replace(PRODUCT_SECTION_HEADER_RE, '').trim()
  text = text.replace(/<table>[\s\S]*?<\/table>/gi, '').trim()
  text = text.replace(PRODUCT_LIST_TAIL_RE, '').trim()
  if (!structuredEffect && /\*\*产品清单\*\*/.test(text)) {
    text = text.replace(/\*\*方案价值\*\*[\s\S]*?(?=\*\*产品清单\*\*)/, '').trim()
  }
  text = text.replace(/\*\*产品清单\*\*[\s\S]*$/i, '').trim()
  text = text.replace(PRODUCT_MODEL_TOKEN_RE, '')
  text = text.replace(/(?:[，,；;]\s*){2,}/g, '，')
  if (structuredEffect) {
    return text
      .split('\n')
      .map((line) => line.replace(/[ \t]{2,}/g, ' ').trimEnd())
      .join('\n')
      .replace(/\n{3,}/g, '\n\n')
      .trim()
  }
  text = text.replace(/\s{2,}/g, ' ')
  return text.trim()
}

function splitRequirementsBackground(text: string): { intro: string; needs: string } {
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

/** 客户需求展示清洗 */
export function cleanRequirementsDisplay(
  content: string | null | undefined,
  companyName?: string,
): string {
  let text = sanitizeDisplayText(content, companyName)
  if (!text || PLACEHOLDER_REQUIREMENTS.test(text) || /见原文|见正文|详见原文/.test(text)) return ''
  if (/CONTENTS/i.test(text) || (/目录/.test(text) && /\d{2}/.test(text) && /(?:银行|景区|火锅)/.test(text))) {
    return ''
  }
  if (isForeignCustomerContent(text, companyName)) return ''

  text = extractProjectRequirements(text, companyName)

  const bgCut = text.search(/(?:成立于|始建于|公司创建于|挂牌成立|是一所|始建于)/)
  if (bgCut > 80 && bgCut < text.length * 0.55) {
    text = text.slice(bgCut).replace(/^(?:成立于|始建于|公司创建于)[^\n。]{0,120}[。；;]\s*/, '').trim()
  }

  const { needs } = splitRequirementsBackground(text)
  if (needs && needs.length >= 12) text = needs

  text = cutAtPollutionBoundary(text)
  text = stripPptCaseListFooter(text)
  text = stripPptPollution(text, companyName)
  text = text.replace(/\s*信锐解决方案\s*$/g, '').trim()
  text = text.replace(/^[（(]\d+[)）][^\n]{0,40}\n(?=[（(]\d+[)）])/gm, '').trim()

  text = preserveLineLeadNumberedItems(text)
  text = normalizeNumberedListBoundaries(text)
  text = normalizeParenNumberedBoundaries(text)

  return stripSecretProductContent(text)
}

/** 收紧加粗标记旁空格，但保留 **2** **标题** 类分节 */
export function normalizeBoldSpacing(text: string): string {
  return text
    .replace(/\*\*(\d{1,2})\*\*\s+\*\*/g, '**$1** **')
    .replace(/\*\*\s+(?!\*\*)/g, '**')
    .replace(/(?<!\*\*)\s+\*\*/g, '**')
}

/** 修复 PPT 列表粘连：「；**3、**」→「； 3、**」等 */
export function normalizeNumberedListBoundaries(text: string): string {
  return text
    .replace(/([；;])\s*\*\*(\d+[、.．])/g, '$1 $2')
    .replace(/\*\*(\d+[、.．])/g, ' $1')
    .replace(/([。．!?！？])\s*(\d+[、.．])/g, '$1\n\n$2')
    .replace(/(\d+[、.．])\s*\*\*([^*：:\n]{2,24})\*\*\s*[：:]/g, '$1 **$2**：')
    .replace(/([；;])\s*(\d+[、.．])/g, '$1\n\n$2')
    .replace(/([^\s*\n])\*\*([\u4e00-\u9fff]{2,24})\*\*/g, '$1\n\n**$2**')
}

/** PPT 方案优势条：**(1) 标题**—— / **(1) 标题——** 前补换行 */
export function normalizeParenNumberedBoundaries(text: string): string {
  return text
    .replace(/([；;])\s*(\*\*\s*[（(])/g, '$1\n\n$2')
    .replace(/(\*\*[^*]+?\*\*)\s*(\*\*\s*[（(])/g, '$1\n\n$2')
    .replace(/([。！？!?])\s*(\*\*\s*[（(])/g, '$1\n\n$2')
}

/** 保留 ①②③ / 1引入 类行首编号，避免清洗时把多条方案粘成一段 */
function preserveLineLeadNumberedItems(text: string): string {
  return text
    .replace(/([；;。！？!?])\s*(\n\s*)?(\d+)(?=[\u4e00-\u9fff])/g, '$1\n\n$3')
    .replace(/([；;。！？!?])\s*(\n\s*)?([①②③④⑤⑥⑦⑧⑨⑩⑪⑫])(?=[\u4e00-\u9fff])/g, '$1\n\n$3')
    .replace(/(^|\n)(\d+)(?=[\u4e00-\u9fff])/g, '$1$2')
    .replace(/(^|\n)([①②③④⑤⑥⑦⑧⑨⑩⑪⑫])(?=[\u4e00-\u9fff])/g, '$1$2')
}

/** 去掉方案介绍中 PPT 解析残留的页码、拓扑碎片与内嵌需求段 */
export function cleanSolutionDisplay(
  content: string | null | undefined,
  companyName?: string,
): string {
  let text = stripForeignOrgLeadPollution(
    stripTopologyDiagramText(sanitizeDisplayText(content, companyName)),
    companyName,
  )
  if (!text) return ''
  if (looksLikeRequirementsNotSolution(text)) return ''
  text = stripPptCaseListFooter(text)
  if (!text) return ''
  if (isForeignCustomerContent(text, companyName)) return ''

  text = preserveLineLeadNumberedItems(text)

  const isSchool = /(?:学校|学院|大学|师范|职院|实验|小学|中学|幼儿园)/.test(companyName || '')
  if (
    !isSchool &&
    /光照强度传感器|教体局底下|教室情景面板|传感器层三部分|调光电源为控制类/.test(text)
  ) {
    return ''
  }

  text = stripNextCaseBlock(text, companyName)
  text = stripPptTailArtifacts(text, companyName)
  text = normalizeBoldSpacing(text)
  text = normalizeStarNumberedMarkers(text)
  text = normalizeNumberedListBoundaries(text)
  text = normalizeParenNumberedBoundaries(text)

  const embeddedNeeds = text.search(/\s\*\*\d+、(?:用户|客户)/)
  if (embeddedNeeds > 60) text = text.slice(0, embeddedNeeds).trim()

  const inlineNeeds = text.search(/\s\*\*(?:客户|用户)需求\*\*/)
  if (inlineNeeds > 60) text = text.slice(0, inlineNeeds).trim()

  const plainNeeds = text.search(/(?:^|\s)(?:客户|用户)需求\s+/)
  if (plainNeeds > 80) text = text.slice(0, plainNeeds).trim()

  const companyBlock = text.search(
    /\*\*[\u4e00-\u9fff]{4,40}(?:股份有限公司|有限公司|有限责任公司|医院|中心|局|馆)\*\*/,
  )
  if (companyBlock > 100) {
    const blockName = text.slice(companyBlock).match(/\*\*([^*]+)\*\*/)?.[1] || ''
    const name = sanitizeCustomerDisplayName(companyName)
    if (name && blockName && !name.includes(blockName) && !blockName.includes(name)) {
      text = text.slice(0, companyBlock).trim()
    }
  }
  if (companyName) {
    const esc = companyName.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    text = text.replace(new RegExp(`\\s*\\*\\*${esc}\\*\\*[\\s\\S]*$`), '').trim()
  }

  const diagram = text.search(
    /\s+\d{1,2}\s+\*\*[^*]+(?:中心|总部|分行|支行|DMZ|internet)[^*]*\*\*|\s+\*\*internet\*\*|\s+网络控制器\s+审计/i,
  )
  if (diagram > 80) text = text.slice(0, diagram).trim()

  text = text
    .replace(/\s*\*\*典型案例[：:][^*]+\*\*.*$/s, '')
    .replace(/\s*#?\s*\d*\s*\*\*(?:其他案例|精选案例)[^*]*\*\*.*$/s, '')
    .replace(/(?:\s|^)\*\*主要产品\*\*.*$/s, '')
    .replace(
      /(?:\s*(?:\*\*>\*\*|\*\*>>\*\*|>>)\s*)+(?:\*\*)?网络拓扑图(?:\*\*)?(?:\s*\d{1,2})?(?:\s*[\u4e00-\u9fff]{2,8}办事处地址[：:].*)?$/s,
      '',
    )
    .replace(/[\u4e00-\u9fff]{2,8}办事处地址[：:].*$/s, '')
    .replace(/(?:信锐(?:网络)?控制器自带(?:大屏展示)?|www\.[a-z0-9.-]+).*$/is, '')
    .replace(/[;；]\s*\d{1,2}(?:\s+\*\*[^*]{2,40}\*\*)?\s*$/g, '')
    .replace(/\s+\d{1,2}\s+\*\*[^*]{2,40}\*\*\s*$/g, '')
    .replace(/\*\*0?\d{1,2}\*\*\s*(?:\*\*[^*]{2,40}\*\*)?\s*$/g, '')
    .replace(
      /(?:\s*###\s*)?\*\*[2-9]\d*\*\*(?:\s*###\s*\*\*[2-9]\d*\*\*)+\s*$|\s*###\s*\*\*[2-9]\d*\*\*\s*$/g,
      '',
    )
    .replace(/\s*\*[\u4e00-\u9fa5]{2,16}(?:拓扑|架构)[^*]*\*\*.*$/s, '')
    .replace(/\s*\*{1,3}\d{1,2}\*\*\s*$/g, '')
    .trim()

  text = stripPptTailArtifacts(text, companyName)

  if (isInvalidSolutionContent(text)) return ''
  if (companyName && /雄韬/.test(companyName)) {
    text = text.replace(/正如喜茶IT部门[^。]*[。]?.*$/s, '').trim()
  }
  const adv = text.search(/\*\*信锐方案优势\*\*/)
  if (adv > 120) {
    const tail = text.slice(adv + '**信锐方案优势**'.length).trim()
    text = tail.length > 24 ? tail : ''
  }
  text = stripTrailingTopologyLabelRun(stripOrphanMarkdownSymbols(text))
  return stripSecretProductContent(stripTrailingSymbolArtifacts(text))
}

const PPT_PROTECTED_PHRASES = ['客户需求', '用户需求', '方案设计', '方案效果', '客户简介', '全框1:1']

const PLACEHOLDER_REQUIREMENTS =
  /^(?:见正文|见原文(?:需求段|方案段)?|见需求|见方案|暂无需求|暂无|无|项目需求|方案价值|项目背景|信锐解决方案)$/
const SEE_ORIGINAL_TOKEN_RE = /见原文(?:需求段|方案段)?|见正文|详见原文/g
const TRAILING_SEE_ORIGINAL_RE =
  /[\s，,；;：:]*(?:\*\*)?(?:客户|用户)?(?:需求|痛点|方案)?(?:\*\*)?\s*(?:见原文(?:需求段|方案段)?|见正文|见需求|见方案)\s*$/i

/** 去掉「见原文」类占位，保留可展示正文 */
export function stripSeeOriginalReferences(content: string | null | undefined): string {
  let text = (content || '').trim()
  if (!text) return ''
  if (PLACEHOLDER_REQUIREMENTS.test(text)) return ''

  let prev = ''
  while (prev !== text) {
    prev = text
    text = text.replace(TRAILING_SEE_ORIGINAL_RE, '').trim()
    text = text.replace(/[\s，,；;]*(?:\*\*)?(?:客户|用户)需求(?:\*\*)?\s*$/i, '').trim()
  }

  const kept: string[] = []
  for (const rawLine of text.split('\n')) {
    let line = rawLine.replace(TRAILING_SEE_ORIGINAL_RE, '').trim()
    if (!line) continue
    if (PLACEHOLDER_REQUIREMENTS.test(line)) continue
    if (/见原文|见正文|详见原文/.test(line)) {
      line = line.replace(SEE_ORIGINAL_TOKEN_RE, '').trim().replace(/^[，,；;：:\s]+/, '')
    }
    if (line) kept.push(line)
  }
  text = kept.join('\n').trim()
  if (!text) return ''
  if (/见原文|见正文|详见原文/.test(text)) {
    const stripped = text.replace(SEE_ORIGINAL_TOKEN_RE, '').trim().replace(/^[，,；;：:\s]+/, '')
    if (stripped.length < 20) return ''
    text = stripped
  }
  return text
}

const PPT_CASE_LIST_FOOTER =
  /(?:部分产品|部分落地案例|更多落地案例|区域部分落地案例|行业部分落地案例|排名不分先后|扫描关注\s*信锐技术(?:公众号|微信视频号))/i

const REQUIREMENTS_ONLY_HINTS =
  /需要有保障|要求[\u4e00-\u9fa5，,、\s]{0,24}(?:统\s*一|统一|能|支持|实现)|减轻[\u4e00-\u9fa5，,、\s]{0,24}(?:压力|负担)/

const BID_SPEC_SOLUTION =
  /通过无线平台与能够有效的掌握|要求无线网络(?:能|需在|应在|支持|在)|通过(?:游客|学生).*?(?:实名认证|认证).*?要求无线网络/

const REAL_SOLUTION_HINTS =
  /采用|部署|建设|实现|组网|方案设计|全光(?:网|方案)?|Wi-?Fi|交换机|控制器|网关|NAP-|NAC-|信锐技术|无线网络解决方案|信锐(?:提供|助力|方案)/i

function stripPptCaseListFooter(text: string): string {
  let body = text.trim()
  if (!body) return ''
  const patterns = [
    /\s部分产品\s*/,
    /部分落地案例/,
    /更多落地案例/,
    /扫描关注\s*信锐/,
    /\*\*信锐服务/,
  ]
  let cutAt = body.length
  for (const pattern of patterns) {
    const match = body.match(pattern)
    if (match && match.index !== undefined && match.index > 20 && match.index < cutAt) {
      cutAt = match.index
    }
  }
  body = body.slice(0, cutAt).trim().replace(/[。，,；;]+$/g, '')
  body = body
    .replace(
      /\*\*信锐(?:贵州办)?[^*]*(?:落地案例|普教客户|职教客户|高\/职教客户)[^*]*\*\*/g,
      '',
    )
    .trim()
  return body.replace(PPT_CASE_LIST_FOOTER, '').trim()
}

function looksLikeRequirementsNotSolution(text: string): boolean {
  const body = stripPptCaseListFooter(text)
  if (!body || body.length < 12) return false
  if (BID_SPEC_SOLUTION.test(body)) return true
  if (REAL_SOLUTION_HINTS.test(body)) return false
  const needHits =
    (body.match(new RegExp(REQUIREMENTS_ONLY_HINTS.source, 'g')) || []).length +
    (body.match(/要求/g) || []).length
  if (needHits >= 1) return true
  if (PPT_CASE_LIST_FOOTER.test(text)) return true
  return false
}

/** 修复 PPT 抽取残缺加粗（仅补单侧 **，不改动已成对的 **标题**） */
/** PPT 误解析：*1** / *2** → 可分段编号列表 */
export function normalizeStarNumberedMarkers(text: string): string {
  return text
    .replace(/(?:^|[\s。；;!！?？])\*(\d{1,2})\*\*/g, (match, digit: string, offset: number) => {
      const prefix = offset > 0 ? match[0] : ''
      return `${prefix}\n\n${digit}. `
    })
    .replace(/\*{2,3}([\u4e00-\u9fa5]{2,16}(?:拓扑|架构)[^*]*)\*\*/g, '')
    .replace(/\s*\*\d{1,2}\*\*\s*$/g, '')
}

export function fixMalformedBold(text: string): string {
  let body = normalizeStarNumberedMarkers(text)
    .replace(/\*\*([1-9])\*\*/g, (match, _digit, offset, str) => {
      if (/^\s*\*\*[^*\d]/.test(str.slice(offset + match.length))) return match
      return _digit
    })
    .replace(
      /([\u4e00-\u9fffA-Za-z0-9·（）()（）\d]{2,24})\*\*(?!\*)/g,
      (match, word: string, offset: number, str: string) => {
        const pairs = (str.slice(0, offset).match(/\*\*/g) || []).length
        if (pairs % 2 === 1) return match
        return `**${word}**`
      },
    )
    .replace(/\*{4,}/g, '**')
  if ((body.match(/\*\*/g) || []).length % 2 === 1) {
    body = body.replace(/\*\*([^*\n]{1,32})$/, '$1').trim()
    if ((body.match(/\*\*/g) || []).length % 2 === 1) {
      body = body.replace(/\*+$/, '').trim()
    }
  }
  return body
}

/** 去掉「第三章 … 精选案例」类合集页眉及客户简称重复 */
export function stripChapterCatalogPrefix(
  text: string,
  companyName?: string,
): string {
  let body = text.trim()
  if (!body) return ''
  body = body
    .replace(
      /^第[一二三四五六七八九十百\d]+章\s*(?:信锐)?[\u4e00-\u9fa5A-Za-z0-9\s]{2,48}精选案例\s*/,
      '',
    )
    .replace(/^第[一二三四五六七八九十百\d]+章信锐[\u4e00-\u9fa5]{2,40}精选案例/, '')
  if (companyName && companyName.length >= 6) {
    const idx = body.indexOf(companyName)
    if (idx > 0 && idx < 96 && /精选案例|第.+章|信锐技术/.test(body.slice(0, idx))) {
      body = body.slice(idx)
    }
    const escaped = companyName.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    body = body.replace(
      new RegExp(`^([\\u4e00-\\u9fa5]{2,12})(${escaped})`),
      (match, alias: string) =>
        companyName.includes(alias) && alias !== companyName ? companyName : match,
    )
  }
  return body.trim()
}

/** 截断混排的下一案例 / 页脚起点 */
function cutAtPollutionBoundary(text: string): string {
  const patterns = [
    /\d{1,2}\s+[\u4e00-\u9fa5\s]{2,24}行业(?:精选)?案例集/,
    /\*\*\d{1,2}\*\*(?!\s*\*\*[^*]{2,})/,
    /\d+\.\d+\s+[\u4e00-\u9fa5]{2,16}(?:精选)?案例/,
    /(?:—N—|―{2,})\s*\*\*/,
    /\*\*(?:ABOUT|医院简介|精选案例)\*\*/i,
    /(?:0[1-9]|1[0-9])\s+[\u4e00-\u9fa5]{2,10}行业案例\s+(?:0[1-9]|1[0-9])\s/,
  ]
  let cutAt = text.length
  for (const pattern of patterns) {
    const match = text.match(pattern)
    if (match && match.index !== undefined && match.index > 48 && match.index < cutAt) {
      cutAt = match.index
    }
  }
  return text.slice(0, cutAt).trim()
}

/** 去掉 PPT 页眉页脚、网址、案例集名等污染 */
export function stripPptPollution(text: string, companyName?: string): string {
  let result = cutAtPollutionBoundary(text)
    .replace(/[》〉]\s*$/g, '')
    .replace(/\s*[-—]{3,}[^-—\n]{2,24}[-—]{3,}\s*/g, ' ')
    .replace(/\s*\d+\.\d+\s+[\u4e00-\u9fa5]{2,16}(?:案例|医院|学校)[^\n。]{0,40}/g, ' ')
    .replace(
      /\s*(?:(?:0[1-9]|1[0-9]|2[0-4])\s+[\u4e00-\u9fa5\s]{2,20}行业(?:精选)?案例(?:集)?\s*)+$/g,
      '',
    )
    .replace(
      /\s*(?:0[1-9]|1[0-9]|2[0-4])\s*[\u4e00-\u9fa5\s]{0,12}(?:行业)?(?:精选)?案例(?:集)?[\s.*》〉]*$/g,
      '',
    )
    .replace(/\s*\d{1,2}\s*[\u4e00-\u9fa5\s]{0,10}(?:行业)?精选案例集[\s.*》〉]*$/g, '')
    .replace(/\s*(?:0[1-9]|1[0-9])\s*www\.[a-z0-9.-]+\.(?:com|cn)\b[\s\S]*$/gi, '')
    .replace(/\s*www\.[a-z0-9.-]+\.(?:com|cn)\b[\s\S]*$/gi, '')
    .replace(/\s*医疗行业IPS?IP[\s*]*$/gi, '')
    .replace(/\s*信锐(?:网络)?(?:金融|医疗|商企)?精选案例[\s\S]*$/g, '')
    .replace(/\s*>\s*>?\s*网络拓扑图[\s\S]*$/g, '')
    .replace(/\s*设计\s*$/g, '')
    .trim()

  if (companyName && companyName.length >= 4) {
    const escaped = companyName.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    result = result.replace(new RegExp(`\\s*${escaped}\\s*$`), '')
  }
  return result.replace(/\s{2,}/g, ' ').trim()
}

/** 去掉 Markdown 列表符，避免与 emoji 分点叠成双圆点 */
export function stripMarkdownListMarkers(text: string): string {
  return text
    .split('\n')
    .map((line) => line.replace(/^\s*[-*+•]\s+/, '').trimEnd())
    .join('\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
}

/** 统一展示层清洗：空格合并、尾注、页脚、残缺加粗 */
/** 修复 MinerU/PPT 抽取常见 OCR 断行与字符丢失 */
export function repairMineruOcrGarbage(content: string | null | undefined): string {
  let text = (content || '').trim()
  if (!text) return ''
  text = text.replace(
    /((?:\*\*)?★\s*极致可靠\s*[,，]\s*业务不掉线\s*[：:](?:\*\*)?)\s*T\s*[,，]/g,
    '$1 TS7900系列采用芯片级双重保障设计，',
  )
  text = text.replace(/还支持DCIM接\s*/g, '还支持DCIM模块，')
  text = text.replace(/支持各\s*[,，\s;；.．]*口\s*[,，\s;；.．]*个模块/g, '支持各光口、各个模块')
  text = text.replace(/支持热插拔系统无间断转发\s+线卡/g, '支持热插拔系统无间断转发，线卡')
  const kept: string[] = []
  for (const line of text.split('\n')) {
    const stripped = line.trim()
    if (!stripped) {
      kept.push('')
      continue
    }
    const core = stripped.replace(/[\s;；,，.．、：:\-]/g, '')
    if (stripped.length >= 20 && core.length <= 3) continue
    if (/^[\s;；,，.．、：:\-]+$/.test(stripped)) continue
    kept.push(line)
  }
  return kept.join('\n').replace(/\n{3,}/g, '\n\n').trim()
}

function stripLeadingColons(text: string): string {
  return text
    .split('\n')
    .map((line) => line.replace(/^\s*(?:[：:])+/, '').trimEnd())
    .join('\n')
}

function stripLeadingPunctuationArtifacts(text: string): string {
  return text.replace(/^[;；,，:：\s]+/, '').trim()
}

function stripForeignOrgLeadPollution(text: string, companyName?: string): string {
  let body = stripLeadingPunctuationArtifacts(text)
  const name = sanitizeCustomerDisplayName(companyName)
  if (!body || !name) return body
  const lead = body.match(
    /^[\u4e00-\u9fff（）()·]{4,48}(?:教育局|教育科技|人民医院|中医院|有限公司|股份有限公司)/,
  )
  if (!lead) return body
  const nc = name.replace(/[\s（）()]/g, '')
  const oc = lead[0].replace(/[\s（）()]/g, '')
  if (!oc || nc.includes(oc) || oc.includes(nc)) return body
  const salvaged = body.match(
    /(?:\*\*满足[\s\S]{40,}|\*\*[^*\n]{2,20}\*\*\s*[：:][\s\S]{40,})/,
  )
  if (salvaged && salvaged.index != null && salvaged.index > 12) {
    return body.slice(salvaged.index).trim()
  }
  return ''
}

export function sanitizeDisplayText(
  content: string | null | undefined,
  companyName?: string,
): string {
  let text = repairMineruOcrGarbage(stripSeeOriginalReferences(content))
  text = dedupeAdjacentOrgName(dedupeRepeatedBlock(text))
  if (!text) return ''

  text = stripPptMarkdownDebris(text)
  text = collapsePptCharSpacing(stripPageCitations(fixMalformedBold(text)))
  text = stripPptPollution(text, companyName)
  text = stripMarkdownListMarkers(
    normalizeBulletChars(text).replace(/(?:^|\n)\s*:\s*/g, '\n'),
  )
  text = stripPptTailArtifacts(text, companyName)
  text = stripPptPollution(text, companyName)
  text = stripLeadingColons(text)
  text = stripTrailingSymbolArtifacts(text)

  return text.replace(/\n{3,}/g, '\n\n').trim()
}

/** PPT 单字拆空格：微量 元 素 → 微量元素，7 0 → 70 */
export function collapsePptCharSpacing(text: string): string {
  const tokens: string[] = []
  let working = text
  PPT_PROTECTED_PHRASES.forEach((phrase, index) => {
    const token = `\uE000${index}\uE001`
    tokens.push(token, phrase)
    working = working.split(phrase).join(token)
  })

  working = working
    .replace(/([\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])/g, '$1')
    .replace(/(\d)\s+(?=\d)/g, '$1')
    .replace(/([a-zA-Z])\s+(?=[a-zA-Z])/g, '$1')
    .replace(/\s+([，。；、：！？）)])/g, '$1')
    .replace(/([(（])\s+/g, '$1')
    .replace(/\s{2,}/g, ' ')

  for (let i = 0; i < tokens.length; i += 2) {
    working = working.split(tokens[i]).join(tokens[i + 1])
  }

  return working.trim()
}

/** 去掉 PPT 尾注页码如 [10] */
export function stripPageCitations(text: string): string {
  return text.replace(/\s*\[\d{1,3}\]\s*/g, ' ').replace(/\s{2,}/g, ' ').trim()
}

/** 去除连续顿号/空枚举（、 、 、）等符号冗余 */
export function normalizePunctuationRedundancy(text: string | null | undefined): string {
  let t = (text || '').trim()
  if (!t) return ''
  t = t.replace(/、\s*\+\s*、/g, '、')
  t = t.replace(/、\s*\+/g, '')
  t = t.replace(/、\s*\/\s*(?=[\u4e00-\u9fa5A-Za-z0-9])/g, '、')
  t = t.replace(/([：:])、+/g, '$1')
  t = t.replace(/(?:\s*、\s*){2,}/g, '、')
  t = t.replace(/、{2,}/g, '、')
  t = t.replace(/，{2,}/g, '，')
  t = t.replace(/。{2,}/g, '。')
  t = t.replace(/、+，/g, '，')
  t = t.replace(/，+、/g, '，')
  t = t.replace(/、+(?=[，,；;。！？!?])/g, '')
  t = t.replace(/、+(?=[)）])/g, '')
  return t.trim()
}

/** 客户简介展示清洗 */
export function cleanIntroDisplay(
  content: string | null | undefined,
  companyName?: string,
): string {
  let text = sanitizeDisplayText(content, companyName)
  if (!text) return ''
  if (isForeignCustomerContent(text, companyName)) return ''

  text = stripArchivalMetadataBlob(stripCaseIntroPollution(text))
  text = stripChapterCatalogPrefix(text, companyName)

  const needsIdx = text.search(/(?:\*\*)?(?:客户|用户)需求(?:\*\*)?\s+/)
  if (needsIdx > 40) text = text.slice(0, needsIdx).trim()

  if (companyName && companyName.length >= 4) {
    const escaped = companyName.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    text = text.replace(new RegExp(`^${escaped}${escaped}`), companyName)
    text = text.replace(new RegExp(`^${escaped}\\s+${escaped}\\s*`), `${companyName} `)
    text = text.replace(new RegExp(`^${escaped}\\s+`), '')
  }

  text = text.replace(/([^\n])(\*\*[^*\n]{2,30}\*\*)/g, '$1\n\n$2')
  text = text.replace(/\n{3,}/g, '\n\n').trim()
  text = normalizePunctuationRedundancy(stripMarkdownForPlainText(text))
  return text
}

export function normalizeCaseMarkdown(
  content: string | null | undefined,
  companyName?: string,
): string {
  let text = sanitizeDisplayText(content, companyName)
  if (!text) return ''

  text = text.replace(
    /\s*(?:0[1-9]|1[0-9])\s+[\u4e00-\u9fa5]+行业案例(?:\s+(?:0[1-9]|1[0-9])\s+[\u4e00-\u9fa5]+行业案例)*\s*$/g,
    '',
  )
  text = text.replace(/\s*#\s*\d+\s*\*\*[\u4e00-\u9fa5]+案例\*\*\s*$/g, '')

  text = text.replace(/([^\n])(#{1,3}\s)/g, '$1\n\n$2')
  text = text.replace(/([^\n])(【[^】]+】)/g, '$1\n\n$2')
  text = text.replace(/([^\n])(\*\*(?:客户|用户)需求\*\*)/g, '$1\n\n$2')
  text = text.replace(/([^\n])(\*\*(?:客户|用户)背景\*\*)/g, '$1\n\n$2')

  text = text.replace(/([。；;！？!?])\s*-\s+(?=\*\*|[\u4e00-\u9fa5(（【])/g, '$1\n\n- ')
  text = text.replace(/\s-\s+(?=【)/g, '\n\n- ')

  text = text.replace(/([；;。！？!?]|^)\s*(\d+[、.．)）]\s*)/gm, '$1\n\n$2')
  text = text.replace(/([；;。！？!?]|^)\s*(\*\*[（(]\d+[）)]\*\*)/gm, '$1\n\n$2')
  text = text.replace(/([；;。！？!?]|^)\s*(\*\*[^*\n]{2,12}\*\*)/gm, (full, p1, bold) => {
    const inner = bold.slice(2, -2)
    if (/^[\p{Extended_Pictographic}\u2600-\u27BF]+$/u.test(inner)) return full
    return `${p1}\n\n${bold}`
  })

  text = text.replace(/\n{3,}/g, '\n\n')
  return stripPptTailArtifacts(text.trim(), companyName)
}
