import type { CaseItem } from '../types/case'
import { displayCustomerName } from './displayName'

export type ImShareClient = 'wecom' | 'wechat'

export type ImSharePrepareResult =
  | { status: 'need-client'; fileName: string }
  | { status: 'ready'; client: ImShareClient; fileName: string; hint: string }

export type ImShareLaunchResult = {
  client: ImShareClient
  fileName: string
  hint: string
}

export function isWeComBrowser() {
  if (typeof navigator === 'undefined') return false
  return /wxwork/i.test(navigator.userAgent)
}

export function isWeChatBrowser() {
  if (typeof navigator === 'undefined') return false
  const ua = navigator.userAgent.toLowerCase()
  return /micromessenger/i.test(ua) && !/wxwork/i.test(ua)
}

/** 附件文件名使用 ASCII，避免企微内置浏览器对中文路径兼容问题 */
export function buildCaseAttachmentFileName(item: CaseItem): string {
  const name = displayCustomerName(item.name)
  const ascii = name
    .normalize('NFKD')
    .replace(/[^\w-]+/g, '_')
    .replace(/^_+|_+$/g, '')
    .slice(0, 72)
  return `${ascii || `case_${item.id}`}.pdf`
}

export function buildCaseAttachmentFile(item: CaseItem, blob: Blob): File {
  return new File([blob], buildCaseAttachmentFileName(item), { type: 'application/pdf' })
}

export class ShareSaveCancelledError extends Error {
  constructor() {
    super('已取消保存')
    this.name = 'ShareSaveCancelledError'
  }
}

export function isShareSaveCancelled(err: unknown): err is ShareSaveCancelledError {
  return err instanceof ShareSaveCancelledError
}

function delay(ms: number) {
  return new Promise<void>((resolve) => window.setTimeout(resolve, ms))
}

async function saveShareFileWithPicker(file: File) {
  const picker = (
    window as Window & {
      showSaveFilePicker?: (options: {
        suggestedName?: string
        types?: Array<{ description?: string; accept: Record<string, string[]> }>
      }) => Promise<FileSystemFileHandle>
    }
  ).showSaveFilePicker
  if (typeof picker !== 'function') return false

  try {
    const handle = await picker({
      suggestedName: file.name,
      types: [{ description: 'PDF', accept: { 'application/pdf': ['.pdf'] } }],
    })
    const writable = await handle.createWritable()
    await writable.write(file)
    await writable.close()
    await delay(300)
    return true
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw new ShareSaveCancelledError()
    }
    return false
  }
}

export async function saveShareFile(file: File) {
  const savedWithPicker = await saveShareFileWithPicker(file)
  if (savedWithPicker) return

  const url = URL.createObjectURL(file)
  const link = document.createElement('a')
  link.href = url
  link.download = file.name
  link.style.display = 'none'
  document.body.appendChild(link)
  link.click()
  link.remove()
  // 等待浏览器开始写入下载，再允许后续拉起 IM
  await delay(500)
  window.setTimeout(() => URL.revokeObjectURL(url), 5000)
}

export function launchImClient(client: ImShareClient) {
  const schemes = client === 'wecom' ? ['wxwork://message', 'wxwork://'] : ['weixin://']
  for (const scheme of schemes) {
    const opened = window.open(scheme, '_blank')
    if (opened) return
  }
  const iframe = document.createElement('iframe')
  iframe.style.display = 'none'
  iframe.src = schemes[0]
  document.body.appendChild(iframe)
  window.setTimeout(() => iframe.remove(), 1500)
}

function defaultClient(): ImShareClient {
  if (isWeComBrowser()) return 'wecom'
  if (isWeChatBrowser()) return 'wechat'
  return 'wecom'
}

function buildLaunchHint(client: ImShareClient, fileName: string): string {
  const appName = client === 'wecom' ? '企业微信' : '微信'
  const inApp = (client === 'wecom' && isWeComBrowser()) || (client === 'wechat' && isWeChatBrowser())
  if (inApp) {
    return `PDF 已保存（${fileName}），请在${appName}中选择联系人，点击「+」→「文件」发送`
  }
  return `PDF 已保存（${fileName}），正在打开${appName}，请选择联系人发送该文件`
}

/** 先下载附件，再决定是否需要用户选择 IM 客户端 */
export async function prepareCaseShareFile(file: File): Promise<ImSharePrepareResult> {
  await saveShareFile(file)
  const fileName = file.name

  if (!isWeComBrowser() && !isWeChatBrowser()) {
    return { status: 'need-client', fileName }
  }

  const client = defaultClient()
  return {
    status: 'ready',
    client,
    fileName,
    hint: buildLaunchHint(client, fileName),
  }
}

/** 附件已下载后，仅拉起 IM 客户端 */
export function launchCaseShareClient(client: ImShareClient, fileName: string): ImShareLaunchResult {
  const inTargetApp =
    (client === 'wecom' && isWeComBrowser()) || (client === 'wechat' && isWeChatBrowser())
  if (!inTargetApp) {
    launchImClient(client)
  }
  return {
    client,
    fileName,
    hint: buildLaunchHint(client, fileName),
  }
}
