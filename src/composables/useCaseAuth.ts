import { ref } from 'vue'
import { fetchCaseAuthConfig, fetchCaseAuthSession, isCaseApiUnavailable, type CaseAuthSession } from '../api/caseApi'
import { buildCaseAiDevMockSession } from '../config/caseAiDevMock'
import { CASE_AUTH_REQUIRED, CASE_LOGIN_URL } from '../config/caseAuth'
import {
  captureTokenFromUrl,
  clearCaseAuthToken,
  getCaseAuthToken,
  setCaseAuthToken,
} from '../utils/caseAuthToken'

const ready = ref(false)
const session = ref<CaseAuthSession | null>(null)

function redirectToLogin(loginUrl?: string) {
  const target = (loginUrl || CASE_LOGIN_URL).trim()
  if (!target) return
  window.location.replace(target)
}

export function useCaseAuthState() {
  return { ready, session }
}

export async function ensureCaseAuth(): Promise<CaseAuthSession | null> {
  if (ready.value) return session.value

  let authRequired = CASE_AUTH_REQUIRED
  let loginUrl = CASE_LOGIN_URL
  try {
    const config = await fetchCaseAuthConfig()
    authRequired = config.required
    loginUrl = config.login_url || loginUrl
  } catch (err) {
    if (isCaseApiUnavailable(err)) {
      ready.value = true
      throw err
    }
    // 配置接口其它错误时沿用前端环境变量
  }

  const token = captureTokenFromUrl() || getCaseAuthToken()
  if (!token) {
    if (authRequired) {
      redirectToLogin(loginUrl)
      return null
    }
    const devSession = buildCaseAiDevMockSession()
    if (devSession) {
      session.value = devSession
      ready.value = true
      return devSession
    }
    ready.value = true
    return null
  }

  setCaseAuthToken(token)
  try {
    const profile = await fetchCaseAuthSession()
    session.value = profile
    ready.value = true
    return profile
  } catch (err) {
    if (isCaseApiUnavailable(err)) {
      ready.value = true
      throw err
    }
    clearCaseAuthToken()
    if (authRequired) {
      redirectToLogin(loginUrl)
      return null
    }
    ready.value = true
    throw err
  }
}

export function handleCaseAuthFailure(detail?: { login_url?: string }) {
  clearCaseAuthToken()
  ready.value = false
  session.value = null
  if (!CASE_AUTH_REQUIRED) return
  redirectToLogin(detail?.login_url)
}
