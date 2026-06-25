import type { SortOption, TypeFilter } from '../types/case'

/** 客户原始提问清洗：去首尾空白、合并连续空格 */
export function normalizeCaseSearchQuery(text: string): string {
  return (text || '').trim().replace(/\s+/g, ' ')
}

/**
 * 智能搜索单轮 user 消息：同一 Agent 完成两件事（能力在模板/Skill 中已具备）：
 * - 【总结】检索案例知识库分片后自行总结
 * - 【填槽】依据案例库表结构生成 SQL 填槽 JSON，供前端转发 sql-search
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

  return `【本轮：客户案例智能搜索】
由你（已具备案例知识库 + 案例库 SQL 填槽 schema）一次完成两项输出，前端分别解析使用：

A. 【总结】先检索已绑定的案例知识库，仅根据命中的分片原文写 2～4 句中文（面向销售；禁止未检索到分片时用常识/意图推断编造；禁止输出英文思考/系统规则）
B. 【填槽】根据案例表结构理解用户问题，输出 case_query_ai_search.sql 填槽 JSON（程序将据此执行 sql-search 展示列表）

【用户问题】${query}

【页面固定参数，勿写入填槽 JSON】列表范围=${typeLabel}；排序=${params.sort}。${pageHint}

【输出格式 — 两段之间禁止穿插其它内容】
【总结】
（仅纯中文 2～4 句，勿含 { } 或 JSON，勿输出英文）

【填槽】
（仅一行 JSON，首字符 {，末字符 }；勿用 markdown 代码块包裹）

【填槽字段】reasoning, province_core, city_like, industry_like, industry_major_in, product_filter, solution_like, requirements_like, device_min, device_max, scale_bucket, prestige_l2, prestige_domain, customer_like, keyword`
}
