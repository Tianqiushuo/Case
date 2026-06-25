import type { SortOption, TypeFilter } from '../types/case'

/** 客户原始提问清洗：去首尾空白、合并连续空格 */
export function normalizeCaseSearchQuery(text: string): string {
  return (text || '').trim().replace(/\s+/g, ' ')
}

/**
 * 智能搜索 Agent 提示词：先基于知识库写总结，再输出 SQL 填槽 JSON。
 * 填槽字段与 dw_api/sql/case_query_ai_search.sql、POST /cases/agent/sql-search 对齐。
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

  return `【任务】完成两件事（须先检索已绑定的案例知识库分片，再填槽）：
1. 根据知识库检索到的案例分片，写 2～4 句中文总结（面向销售同事，概括匹配方向与代表场景；只能引用分片内容，禁止编造；禁止出现 industry_like、scale_bucket、sql 等字段名）
2. 输出 SQL 填槽 JSON，供程序调用 case_query_ai_search.sql 检索结构化案例列表

【用户问题】${query}

【系统已固定，勿写入 JSON】检索范围=${typeLabel}；排序=${params.sort}。${pageHint}

【输出格式 — 违反则视为失败】
先输出：
【总结】
（纯中文 2～4 句，勿用 markdown 代码块）

再输出：
【填槽】
（单独一行 JSON，首字符 {，末字符 }；reasoning 仅内部简述，勿重复总结正文）

【填槽规则】
1. 不要输出 sort、type、page 字段
2. 产品名（无线产品、国产化交换机等）→ 只填 product_filter
3. 教育/学校 → industry_major_in 为 ["普教","高教"]，keyword 留空
4. 体量大/规模最大 → scale_bucket 或 device_min，排序由系统处理
5. 无法检索 → {"refused":true,"reasoning":"原因"}

【可填字段】reasoning, province_core, city_like, industry_like, industry_major_in, product_filter, solution_like, requirements_like, device_min, device_max, scale_bucket, prestige_l2, prestige_domain, customer_like, keyword

【示例】
【总结】
制造业大型项目多集中在华南、华东等区域，常见场景包括厂区无线覆盖、AGV 承载与智能工厂网络建设。

【填槽】
{"reasoning":"制造业行业与大规模设备","industry_like":"制造业","scale_bucket":"大型"}`
}
