import DOMPurify from 'dompurify'
import { marked } from 'marked'

import { normalizeCaseMarkdown } from './caseMarkdownNormalize'

marked.setOptions({
  gfm: true,
  breaks: true,
})

const ALLOWED_TAGS = [
  'p',
  'br',
  'strong',
  'em',
  'h1',
  'h2',
  'h3',
  'h4',
  'ul',
  'ol',
  'li',
  'blockquote',
  'code',
  'pre',
  'hr',
  'a',
  'span',
]

export function renderMarkdown(content: string | null | undefined): string {
  const text = normalizeCaseMarkdown(content)
  if (!text) return ''
  const html = marked.parse(text, { async: false }) as string
  return DOMPurify.sanitize(html, { ALLOWED_TAGS })
}
