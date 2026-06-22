import { CASE_API } from '../config/apiPaths'
import type { CaseItem } from '../types/case'
import { appendCaseAuthQuery, getCaseAuthToken } from '../utils/caseAuthToken'
import { resolveCaseApiBase } from '../utils/caseApiBase'

const API_BASE = resolveCaseApiBase()

export function caseAttachmentUrl(caseId: number, disposition: 'inline' | 'attachment' = 'inline') {
  const path = CASE_API.attachmentPdf(caseId, disposition)
  const withBase = API_BASE ? `${API_BASE}${path}` : path
  return appendCaseAuthQuery(withBase)
}

async function fetchAttachmentBlob(item: CaseItem, disposition: 'inline' | 'attachment') {
  const token = getCaseAuthToken()
  const headers: Record<string, string> = {}
  if (token) headers['X-Case-Token'] = token
  const response = await fetch(caseAttachmentUrl(item.id, disposition), { headers })
  if (!response.ok) {
    const text = await response.text()
    throw new Error(text || 'PDF 读取失败')
  }
  const buffer = await response.arrayBuffer()
  return new Blob([buffer], { type: 'application/pdf' })
}

/** 加载库内原文切片 PDF，返回 blob URL 供 iframe 预览 */
export async function loadCaseAttachmentPreview(item: CaseItem | null): Promise<string> {
  if (!item?.imageReady) {
    throw new Error('该案例暂无配套 PDF')
  }
  const blob = await fetchAttachmentBlob(item, 'inline')
  return URL.createObjectURL(blob)
}

export function revokeAttachmentPreview(url: string) {
  if (url.startsWith('blob:')) URL.revokeObjectURL(url)
}

export async function downloadCaseAttachment(item: CaseItem | null) {
  if (!item?.imageReady) {
    throw new Error('该案例暂无配套 PDF')
  }
  const blob = await fetchAttachmentBlob(item, 'attachment')
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `${item.name}.pdf`
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

function isMobileOrWeChat() {
  if (typeof navigator === 'undefined') return false
  const ua = navigator.userAgent.toLowerCase()
  return /micromessenger|wxwork|android|iphone|ipad|ipod|mobile/i.test(ua)
}

/** 新窗口打开原文 PDF（同步调用，使用 API 直链） */
export function openCaseAttachmentInNewTab(item: CaseItem | null) {
  if (!item?.imageReady) {
    throw new Error('该案例暂无配套 PDF')
  }
  const url = caseAttachmentUrl(item.id, 'inline')
  const opened = window.open(url, '_blank', 'noopener,noreferrer')
  if (!opened && isMobileOrWeChat()) {
    throw new Error('企业微信内可能无法直接预览，请复制链接到系统浏览器打开，或使用「分享」下载 PDF')
  }
}
