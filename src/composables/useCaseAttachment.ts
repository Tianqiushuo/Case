import type { CaseItem } from '../types/case'

const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8001'

export function caseAttachmentUrl(caseId: number, disposition: 'inline' | 'attachment' = 'inline') {
  return `${API_BASE}/api/cases/${caseId}/attachment/pdf?disposition=${disposition}`
}

async function fetchAttachmentBlob(item: CaseItem, disposition: 'inline' | 'attachment') {
  const response = await fetch(caseAttachmentUrl(item.id, disposition))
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
  if (!opened) {
    const link = document.createElement('a')
    link.href = url
    link.target = '_blank'
    link.rel = 'noopener noreferrer'
    document.body.appendChild(link)
    link.click()
    link.remove()
    if (isMobileOrWeChat()) {
      throw new Error('企业微信内可能无法直接预览，请复制链接到系统浏览器打开，或使用「分享」下载 PDF')
    }
  }
}
