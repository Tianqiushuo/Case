-- =============================================================================
-- 案例查询 SQL 脚本
-- 数据库：case_archiving
-- 说明：附件 OSS 迁移后，PDF 通过 case_attachments.oss_path 返回公网链接
--       （如 https://itminio.atrust.sangfor.com/...），不查询 file_data BLOB
-- =============================================================================


-- -----------------------------------------------------------------------------
-- 查询 1：标准案例 — 列表 / 检索（含分段、附件链接、知名度标签）
-- 关联：sales_cases + case_attachments + case_segments
--       + case_prestige_tags + prestige_taxonomy
-- -----------------------------------------------------------------------------

SELECT
    -- 【标识】
    sc.id                                          AS case_id,              -- 案例主键 ID（对外展示 id 即此值）
    'standard'                                     AS case_type,            -- 案例类型：标准案例
    sc.case_key,                                                           -- 案例全局唯一键，如「华北:001」
    sc.case_index,                                                         -- 在同源文件中的序号

    -- 【客户】
    sc.customer_name,                                                      -- 客户名称（卡片标题、筛选）
    sc.registered_company_name,                                            -- 工商注册全称

    -- 【地域】
    sc.region,                                                             -- 合集区域：华北 / 东北 / 安徽 等
    sc.province,                                                           -- 省份
    sc.city,                                                               -- 城市
    sc.district,                                                           -- 区县

    -- 【行业】
    sc.industry_major,                                                     -- 大行业，如 金融、医疗、制造业
    sc.industry_minor,                                                     -- 小行业，如 银行、高教、普教
    sc.industry_detail,                                                    -- 行业明细路径（含斜杠层级）
    CONCAT_WS(' / ', NULLIF(sc.industry_major, ''), NULLIF(sc.industry_minor, ''))
                                                   AS industry_display,     -- 行业展示串：「大行业 / 小行业」

    -- 【案例正文】
    sc.project_scene,                                                      -- 项目场景 / 摘要
    sc.pain_points,                                                        -- 痛点原文（含方案效果等，详情用）
    sc.requirements,                                                       -- 客户需求
    sc.solution,                                                           -- 方案介绍
    sc.project_time,                                                       -- 项目 / 成交时间
    sc.total_amount,                                                       -- 成交金额（元）

    -- 【规模】
    COALESCE(
        sc.device_count,
        CAST(JSON_UNQUOTE(JSON_EXTRACT(sc.raw_json, '$.device_count')) AS UNSIGNED),
        0
    )                                              AS device_count,         -- 设备数量（AP/台等，筛选与排序用）

    -- 【知名度 / 产品】
    sc.industry_prestige,                                                  -- 知名度原始标签串（LLM 输出）
    sc.product_affiliation,                                                -- 产品归属 JSON：[{"major":"","minor":"NAP"},...]
    sc.source_collection,                                                  -- 来源合集文件名 / 区域标识

    -- 【附件 — OSS 链接（迁移后主要取此字段）】
    sc.attachment_key,                                                     -- 附件关联键，关联 case_attachments
    ca.oss_path                                    AS attachment_url,       -- PDF 公网访问链接（OSS 落库 URL）
    ca.storage_path                                AS attachment_storage_path, -- OSS 对象路径 bucket/key
    (ca.oss_path IS NOT NULL)                      AS has_attachment_url,   -- 是否已有 OSS 链接（可直链）
    (sc.attachment_key IS NOT NULL)                AS has_attachment,       -- 是否有关联附件记录
    ca.mime_type                                   AS attachment_mime,      -- 附件 MIME，通常 application/pdf
    ca.file_size                                   AS attachment_size,      -- 附件大小（字节）
    ca.sha256                                      AS attachment_sha256,    -- 附件内容 SHA256
    ca.source_type                                 AS attachment_source_type, -- 切片来源：mineru_sliced / doc_converted
    ca.page_start                                  AS attachment_page_start,-- 源 PDF 起始页（1-based）
    ca.page_end                                    AS attachment_page_end,  -- 源 PDF 结束页（1-based）

    -- 【元数据】
    sc.review_flag,                                                        -- 人工复核标记
    sc.created_at,                                                         -- 创建时间
    sc.updated_at,                                                         -- 更新时间

    -- 【原始 JSON（后端解析产品线等；列表可不返回给 Agent）】
    sc.raw_json,                                                           -- 案例完整原始 JSON
    JSON_EXTRACT(sc.raw_json, '$.products.product_lines')
                                                   AS product_lines_json,   -- 产品线明细 JSON 数组
    JSON_EXTRACT(sc.raw_json, '$.products.product_models')
                                                   AS product_models_json,  -- 产品型号明细 JSON 数组

    -- 【分段溯源（来自 MinerU 页码）】
    cs.id                                          AS segment_id,           -- 分段表主键
    cs.page_start                                  AS segment_page_start,   -- 合集源文件中案例起始页
    cs.page_end                                    AS segment_page_end,     -- 合集源文件中案例结束页

    -- 【知名度受控标签（多对多聚合）】
    GROUP_CONCAT(DISTINCT pt.label_l2 ORDER BY pt.sort_order SEPARATOR '、')
                                                   AS prestige_labels_l2,   -- 标准 L2 标签，如「三甲」「世界500强」
    GROUP_CONCAT(DISTINCT pt.domain_l1 ORDER BY pt.domain_l1 SEPARATOR '、')
                                                   AS prestige_domains_l1   -- 知名度领域 L1：医疗/教育/金融 等

FROM sales_cases AS sc
LEFT JOIN case_attachments AS ca
    ON ca.attachment_key = sc.attachment_key       -- 附件元数据与 OSS 链接
LEFT JOIN case_segments AS cs
    ON cs.id = sc.segment_id                       -- 源文件页码分段
LEFT JOIN case_prestige_tags AS cpt
    ON cpt.sales_case_id = sc.id                   -- 案例—知名度标签关联
LEFT JOIN prestige_taxonomy AS pt
    ON pt.id = cpt.taxonomy_id                     -- 知名度受控词表

-- 筛选条件示例（由 Skill / 接口动态拼接）：
-- WHERE sc.industry_major LIKE '%金融%'
--   AND COALESCE(sc.device_count, 0) >= 1000
--   AND pt.label_l2 = '世界500强'

GROUP BY
    sc.id, sc.case_key, sc.case_index, sc.customer_name, sc.registered_company_name,
    sc.region, sc.province, sc.city, sc.district,
    sc.industry_major, sc.industry_minor, sc.industry_detail,
    sc.project_scene, sc.pain_points, sc.requirements, sc.solution,
    sc.project_time, sc.total_amount, sc.device_count, sc.industry_prestige,
    sc.product_affiliation, sc.source_collection, sc.attachment_key,
    sc.review_flag, sc.created_at, sc.updated_at, sc.raw_json,
    ca.oss_path, ca.storage_path, ca.mime_type, ca.file_size, ca.sha256,
    ca.source_type, ca.page_start, ca.page_end,
    cs.id, cs.page_start, cs.page_end

ORDER BY sc.id
-- LIMIT 10 OFFSET 0
;


-- -----------------------------------------------------------------------------
-- 查询 2：非标准案例 — 列表 / 检索
-- 说明：订单 API + AI 汇总生成，无 PDF 附件，attachment_url 恒为 NULL
-- -----------------------------------------------------------------------------

SELECT
    -- 【标识】
    nsc.id                                         AS case_id,              -- 库内主键
    (1000000 + nsc.id)                             AS public_id,            -- 对外展示 ID（应用层编码规则）
    'nonstandard'                                  AS case_type,            -- 案例类型：非标准案例
    nsc.adhoc_key,                                                         -- 全局唯一键，如 adhoc:sha256(...)

    -- 【客户】
    nsc.customer_query,                                                    -- 用户查询输入的客户名 / 关键词
    nsc.customer_name,                                                     -- 归一化后的客户名
    nsc.registered_company_name,                                            -- 工商注册全称

    -- 【地域】
    nsc.region,                                                            -- 区域
    nsc.province,                                                          -- 省份
    nsc.city,                                                              -- 城市
    nsc.district,                                                          -- 区县

    -- 【行业】
    nsc.industry_major,                                                    -- 大行业
    nsc.industry_minor,                                                    -- 小行业
    nsc.industry_detail,                                                   -- 行业明细
    CONCAT_WS(' / ', NULLIF(nsc.industry_major, ''), NULLIF(nsc.industry_minor, ''))
                                                   AS industry_display,     -- 行业展示串

    -- 【案例正文（AI 汇总）】
    nsc.project_scene,                                                     -- 项目场景摘要
    nsc.pain_points,                                                       -- 痛点（可为空）
    nsc.requirements,                                                      -- 需求（可为空）
    nsc.solution,                                                          -- 方案摘要
    nsc.project_time,                                                      -- 成交 / 项目时间
    nsc.total_amount,                                                      -- 成交金额
    COALESCE(nsc.device_count, 0)                  AS device_count,         -- 设备数量

    -- 【知名度 / 产品】
    nsc.industry_prestige,                                                 -- 知名度标签
    nsc.product_affiliation,                                               -- 产品归属 JSON
    nsc.order_api_source,                                                  -- 订单数据来源，如 api:sangfor_customer

    -- 【附件 — 非标准案例无 PDF】
    NULL                                           AS attachment_url,       -- 无 OSS 链接
    NULL                                           AS attachment_storage_path,
    FALSE                                          AS has_attachment_url,   -- 无直链
    FALSE                                          AS has_attachment,       -- 无附件

    -- 【状态】
    nsc.status,                                                            -- active / superseded / expired
    nsc.created_at,                                                        -- 创建时间
    nsc.updated_at,                                                        -- 更新时间

    -- 【原始 JSON（含订单明细，涉敏时勿暴露给 Agent）】
    nsc.order_raw_json,                                                    -- 深信服订单 API 原始响应
    nsc.ai_raw_json                                                        -- LLM 汇总输出与元数据

FROM non_standard_sales_cases AS nsc
WHERE nsc.status = 'active'                    -- 仅查有效非标准案例

ORDER BY nsc.id
-- LIMIT 10 OFFSET 0
;


-- -----------------------------------------------------------------------------
-- 查询 3：标准案例 — 单条详情（按 case_id）
-- 用途：详情抽屉、Agent 返回单案全文 + PDF 链接
-- -----------------------------------------------------------------------------

SELECT
    sc.id,                                                                 -- 案例主键
    sc.case_key,                                                           -- 案例唯一键
    sc.customer_name,                                                      -- 客户名
    sc.region,                                                             -- 合集区域
    sc.province,                                                           -- 省
    sc.city,                                                               -- 市
    sc.district,                                                           -- 区县
    sc.industry_major,                                                     -- 大行业
    sc.industry_minor,                                                     -- 小行业
    sc.industry_detail,                                                    -- 行业明细
    sc.project_scene,                                                      -- 项目场景
    sc.pain_points,                                                        -- 痛点 / 效果原文
    sc.requirements,                                                       -- 客户需求
    sc.solution,                                                           -- 方案介绍
    sc.project_time,                                                       -- 项目时间
    sc.total_amount,                                                       -- 成交金额
    sc.device_count,                                                       -- 设备数量
    sc.industry_prestige,                                                  -- 知名度原文
    sc.product_affiliation,                                                -- 产品归属 JSON
    sc.source_collection,                                                  -- 来源合集
    sc.attachment_key,                                                     -- 附件关联键
    sc.raw_json,                                                           -- 完整原始 JSON
    sc.created_at,                                                         -- 创建时间
    sc.updated_at,                                                         -- 更新时间

    -- 【附件 OSS 链接】
    ca.oss_path                                    AS attachment_url,       -- PDF 公网链接（OSS 迁移后取此字段）
    ca.storage_path                                AS attachment_storage_path, -- OSS 存储路径
    (ca.oss_path IS NOT NULL)                      AS has_attachment_url,   -- 链接是否可用
    ca.mime_type,                                                          -- 文件类型
    ca.file_size,                                                          -- 文件大小（字节）
    ca.page_start                                  AS attachment_page_start,-- 源 PDF 起始页
    ca.page_end                                    AS attachment_page_end   -- 源 PDF 结束页

FROM sales_cases AS sc
LEFT JOIN case_attachments AS ca
    ON ca.attachment_key = sc.attachment_key

WHERE sc.id = ?                                -- 参数：案例主键 case_id
;


-- -----------------------------------------------------------------------------
-- 查询 4：非标准案例 — 单条详情（按库内 id，非 public_id）
-- 注意：若传入的是对外 id（≥1000000），需先减 1000000 再查询
-- -----------------------------------------------------------------------------

SELECT
    nsc.id,                                                                -- 库内主键
    (1000000 + nsc.id)                             AS public_id,            -- 对外展示 ID
    nsc.adhoc_key,                                                         -- 唯一键
    nsc.customer_query,                                                    -- 查询关键词
    nsc.customer_name,                                                     -- 客户名
    nsc.region,                                                            -- 区域
    nsc.province,                                                          -- 省
    nsc.city,                                                              -- 市
    nsc.industry_major,                                                    -- 大行业
    nsc.industry_minor,                                                    -- 小行业
    nsc.project_scene,                                                     -- 项目场景
    nsc.pain_points,                                                       -- 痛点
    nsc.requirements,                                                      -- 需求
    nsc.solution,                                                          -- 方案
    nsc.device_count,                                                      -- 设备数量
    nsc.product_affiliation,                                               -- 产品归属
    nsc.order_raw_json,                                                    -- 订单原始 JSON
    nsc.ai_raw_json,                                                       -- AI 汇总 JSON
    nsc.created_at,                                                        -- 创建时间
    nsc.updated_at                                                         -- 更新时间

FROM non_standard_sales_cases AS nsc
WHERE nsc.id = ?                               -- 参数：库内 id（非 public_id）
  AND nsc.status = 'active'
;
