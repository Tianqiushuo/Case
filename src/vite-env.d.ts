/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_CASE_API_BASE_URL?: string
  readonly VITE_CASE_API_SAME_ORIGIN?: string
  readonly VITE_CASE_AUTH_REQUIRED?: string
  readonly VITE_CASE_AGENT_TEMPLATE_ID?: string
  readonly VITE_API_BASE_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
