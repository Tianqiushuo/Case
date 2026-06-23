import type { CaseAuthSession } from '../api/caseApi'

export interface CaseAiDevMockConfig {
  enabled: boolean
  workNo: string
  userName?: string
  userCode?: string
  officeName?: string
}

function loadConfig(): CaseAiDevMockConfig | null {
  if (!import.meta.env.DEV) return null
  const localModules = import.meta.glob<{ default: CaseAiDevMockConfig }>(
    './caseAiDevMock.local.ts',
    { eager: true },
  )
  const mod = localModules['./caseAiDevMock.local.ts']
  const cfg = mod?.default
  if (!cfg?.enabled) return null
  const workNo = String(cfg.workNo || '').trim()
  if (!workNo) return null
  return { ...cfg, workNo }
}

const active = loadConfig()

/** 本地 mock 是否启用（仅 DEV + caseAiDevMock.local.ts 存在且 enabled） */
export function isCaseAiDevMockActive(): boolean {
  return active != null
}

export function getCaseAiDevWorkNo(): string | null {
  return active?.workNo ?? null
}

export function buildCaseAiDevMockSession(): CaseAuthSession | null {
  if (!active) return null
  const workNo = active.workNo
  const userCode = (active.userCode || workNo).trim()
  return {
    user_code: userCode,
    work_no: workNo,
    user_name: (active.userName || '本地AI测试').trim(),
    office_name: (active.officeName || '本地开发').trim(),
    office_region: null,
    issued_at: new Date().toISOString(),
  }
}
