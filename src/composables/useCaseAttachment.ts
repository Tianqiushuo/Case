import { CASE_API } from '../config/apiPaths'
import type { CaseItem } from '../types/case'
import { appendCaseAuthQuery, getCaseAuthToken } from '../utils/caseAuthToken'
import { resolveCaseApiBase } from '../utils/caseApiBase'
import {
  buildCaseAttachmentFile,
  type ImShareClient,
  type ImShareLaunchResult,
  type ImSharePrepareResult,
  launchCaseShareClient,
  prepareCaseShareFile,
} from '../utils/imShare'

export type { ImShareClient, ImShareLaunchResult, ImSharePrepareResult }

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
  const file = buildCaseAttachmentFile(item, blob)
  const url = URL.createObjectURL(file)
  const link = document.createElement('a')
  link.href = url
  link.download = file.name
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

async function fetchShareFile(item: CaseItem) {
  const blob = await fetchAttachmentBlob(item, 'attachment')
  return buildCaseAttachmentFile(item, blob)
}

/** 分享案例 PDF：先下载附件，再拉起企业微信/微信 */
export async function prepareCaseShare(item: CaseItem | null): Promise<ImSharePrepareResult> {
  if (!item?.imageReady) {
    throw new Error('该案例暂无配套 PDF')
  }
  const file = await fetchShareFile(item)
  return prepareCaseShareFile(file)
}

/** 附件已下载后，拉起指定 IM 客户端 */
export function launchCaseShare(client: ImShareClient, fileName: string): ImShareLaunchResult {
  return launchCaseShareClient(client, fileName)
}

function isMobileOrWeChat() {
  if (typeof navigator === 'undefined') return false
  return /micromessenger|wxwork|android|iphone|ipad|ipod|mobile/i.test(navigator.userAgent)
}

/** 新窗口打开原文 PDF（同步调用，使用 API 直链） */
export function openCaseAttachmentInNewTab(item: CaseItem | null) {
  if (!item?.imageReady) {
    throw new Error('该案例暂无配套 PDF')
  }
  const url = caseAttachmentUrl(item.id, 'inline')
  const opened = window.open(url, '_blank', 'noopener,noreferrer')
  if (!opened && isMobileOrWeChat()) {
    throw new Error('企业微信内可能无法直接预览，请复制链接到系统浏览器打开，或使用「分享」发送 PDF')
  }
}
