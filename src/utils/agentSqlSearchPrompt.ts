import type { SortOption, TypeFilter } from '../types/case'

/** 客户原始提问清洗：去首尾空白、合并连续空格 */
export function normalizeCaseSearchQuery(text: string): string {
  return (text || '').trim().replace(/\s+/g, ' ')
}

/**
 * 将客户问题包装为「直接输出 SQL 填槽 JSON」的 Agent 提示词。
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
      ? `\n分页：第 ${params.page} 页，每页 ${params.pageSize} 条（仅影响前端展示，填槽可忽略 page）。`
      : ''

  return `你是客户案例检索 SQL 填槽器。根据下方「用户问题」解析检索意图，直接输出唯一 JSON 对象，用于拼入案例库查询 SQL（case_query_ai_search.sql 参数区）。禁止输出 markdown 代码块、禁止输出原始 SQL 字符串、禁止任何 JSON 以外的说明文字。

用户问题：${query}

当前检索：${typeLabel}（type 填 "${params.type}"）；排序偏好 "${params.sort}"。${pageHint}

可用 JSON 字段（未使用可省略或 null）：
reasoning, province_core, city_like, industry_like, industry_major_in,
product_filter, solution_like, requirements_like,
device_min, device_max, scale_bucket,
prestige_l2, prestige_domain, customer_like, keyword,
sort（"综合排序" 或 "按照规模排序"）, type（"standard" 或 "nonstandard"）

规则：
1. reasoning 必填，1-3 句中文说明填槽依据
2. 教育/教育案例/学校 → industry_major_in=["普教","高教"]，keyword 留空
3. 产品名（如国产化交换机、NAP、安视交换机）→ 必须用 product_filter；禁止写入 keyword 或 solution_like
4. 985/世界500强 → prestige_l2 + prestige_domain
5. 问最大/规模最大/体量最大 → sort="按照规模排序"
6. 金融类 → industry_like:"金融" 或 customer_like，勿用 keyword 代替行业约束
7. 禁止查询成交金额/合同额；若用户只问金额，reasoning 说明不可查
8. 若完全无法检索，输出 {"refused": true, "reasoning": "原因"}

只输出 JSON。`
}
