import type { SortOption, TypeFilter } from '../types/case'

/** 客户原始提问清洗：去首尾空白、合并连续空格 */
export function normalizeCaseSearchQuery(text: string): string {
  return (text || '').trim().replace(/\s+/g, ' ')
}

/**
 * 将客户问题包装为「只输出一行 SQL 填槽 JSON」的 Agent 提示词。
 * 字段与 dw_api/sql/case_query_ai_search.sql、POST /cases/agent/sql-search 对齐。
 */
export function buildAgentSqlSearchPrompt(params: {
  query: string
  type: TypeFilter
  sort: SortOption
  page?: number
  pageSize?: number
}): string {
  const query = normalizeCaseSearchQuery(params.query)
  const typeLabel = params.type === 'standard' ? '标准案例' : '非标准案例'
  const pageHint =
    params.page && params.page > 1 && params.pageSize
      ? `分页：第 ${params.page} 页，每页 ${params.pageSize} 条。`
      : ''

  return `【任务】把用户问题转成案例库 SQL 填槽 JSON（对应 case_query_ai_search.sql 的 @变量），供程序解析。你不是聊天助手。

【用户问题】${query}

【系统已固定，勿写入 JSON】检索范围=${typeLabel}；排序=${params.sort}。${pageHint}

【输出格式 — 违反则视为失败】
1. 只输出一行 JSON，首字符 {，末字符 }；禁止 markdown、禁止代码块、禁止英文、禁止思考过程（禁止 Let me / analyze / construct）
2. reasoning 用简短中文（1 句），禁止出现英文双引号字符 "；禁止在 reasoning 里用引号包裹产品名
3. 不要输出 sort、type、page 字段
4. 产品名（无线产品、国产化交换机、NAP 等）→ 只填 product_filter，禁止 keyword / solution_like
5. 教育/学校 → industry_major_in 为 ["普教","高教"]，keyword 留空
6. 无法检索 → {"refused":true,"reasoning":"原因"}

【可填字段】reasoning（必填）, province_core, city_like, industry_like, industry_major_in, product_filter, solution_like, requirements_like, device_min, device_max, scale_bucket, prestige_l2, prestige_domain, customer_like, keyword

【正确示例】
用户问题：应用了无线产品的案例
{"reasoning":"产品词无线产品写入 product_filter","product_filter":"无线产品"}

用户问题：河南教育行业 985 高校
{"reasoning":"省份河南、教育大类、985知名度","province_core":"河南","industry_major_in":["普教","高教"],"prestige_l2":"985","prestige_domain":"教育"}

现在只输出一行 JSON：`
}
