-- =============================================================================
-- 案例搜索结果卡片 — 列表查询 SQL
-- 对应页面：客户案例助手 → 输入自然语言 / 筛选 → 点击「智能搜索」或「搜索」
--            → 下方「详细案例」「精简案例」Tab 中的卡片列表
--
-- 卡片 UI 与字段对应（见 CaseCard.vue）：
--   ┌─────────────────────────────────────────────────────────────┐
--   │ [详细案例|精简案例]  客户名（标题）                            │
--   │ 地域 | 行业 | 规模 | 知名度 | 标准案例 | 世界500强 | …       │  ← meta + tags 合并一行
--   │ 摘要段落（一行描述）                                          │
--   │ [产品标签] NAP、NAC、POE…（保留原位，单独一行）                 │
--   └─────────────────────────────────────────────────────────────┘
--
-- 说明：卡片列表不展示 PDF；OSS 链接在点击「详细案例」进详情抽屉时才用
-- =============================================================================


-- -----------------------------------------------------------------------------
-- 查询 A：详细案例（标准案例 Tab）— 命中后展示在卡片里
-- 数据表：sales_cases（+ 知名度、产品 JSON 辅助列）
-- -----------------------------------------------------------------------------

SELECT
    -- ── 卡片：左上角类型角标 ──
    'standard'                                     AS case_type,            -- 前端显示「详细案例」

    -- ── 卡片：标题行 ──
    sc.id                                          AS case_id,              -- 案例 ID（点击卡片打开详情用）
    sc.customer_name                               AS name,                 -- 客户名，如「招商银行股份有限公司」

    -- ── 卡片：客户名下合并标签行 — 地域（第 1 项）──
    sc.region                                      AS region,               -- 合集区域（有则优先展示）
    sc.province                                    AS province,             -- 省，如「广东」
    sc.city                                        AS city,                 -- 市，如「深圳市」
    -- 前端展示：region 或「province / city」，如「广东 / 深圳市」

    -- ── 卡片：合并标签行 — 行业（第 2 项）──
    sc.industry_major                              AS industry_major,       -- 大行业
    sc.industry_minor                              AS industry_minor,       -- 小行业
    CONCAT_WS(' / ',
        NULLIF(sc.industry_major, ''),
        NULLIF(COALESCE(sc.industry_minor, '其它'), '')
    )                                              AS industry,             -- 如「金融 / 商业银行」

    -- ── 卡片：合并标签行 — 规模（第 3 项）──
    COALESCE(sc.device_count, 0)                   AS scale_number,         -- 设备台数（排序、筛选用）
    CASE
        WHEN COALESCE(sc.device_count, 0) < 100 THEN '100以下'
        ELSE CONCAT(FLOOR(COALESCE(sc.device_count, 0) / 100) * 100, '+')
    END                                            AS scale_display,        -- 展示串，如「300+」「100以下」

    -- ── 卡片：合并标签行 — 知名度 / 机构类型（meta 第 4 项）──
    sc.industry_prestige                           AS fame,                 -- 如「高等院校」
    GROUP_CONCAT(DISTINCT pt.label_l2 ORDER BY pt.sort_order SEPARATOR '、')
                                                   AS prestige_labels,      -- 如「世界500强」「上市公司」，与 meta 合并展示

    -- ── 卡片：合并标签行 — 案例类型与属性 tags（原独立灰标签行，现与 meta 合并）──
    -- 前端固定加「标准案例」+ prestige_labels + 大行业；与上方 meta 同一行展示
    sc.industry_major                              AS tag_industry_major,   -- 如「金融」，与 industry 去重后展示

    -- ── 卡片：摘要段落（合并标签行下方）──
    COALESCE(NULLIF(TRIM(sc.project_scene), ''),
             NULLIF(TRIM(sc.pain_points), ''),
             '')                                   AS summary,              -- 如「无线网络覆盖与安全管理」

    -- ── 卡片：产品标签行（保留原位，摘要下方单独一行）──
    sc.product_affiliation                         AS product_affiliation,  -- 产品归属 JSON，后端转「IOT、NAC…」
    JSON_EXTRACT(sc.raw_json, '$.products.product_lines')
                                                   AS product_lines_json,   -- 产品线原始 JSON，后端 extract_product 用

    -- ── 筛选 / 自然语言检索用到的列（不在卡片直接展示，但决定「是否命中」）──
    sc.customer_name                               AS _filter_customer,     -- 客户名关键词
    sc.project_scene                               AS _filter_scene,        -- 场景关键词
    sc.pain_points                                 AS _filter_pain,         -- 痛点关键词
    sc.requirements                                AS _filter_requirements, -- 需求关键词
    sc.solution                                    AS _filter_solution,     -- 方案关键词
    sc.source_collection                           AS _filter_source,       -- 来源合集

    -- ── 详情抽屉用（列表可不返回；点击卡片后再查）──
    sc.attachment_key                              AS attachment_key,       -- 是否有关联 PDF
    ca.oss_path                                    AS attachment_url        -- OSS 公网链接（进详情后「查看原始资料」）

FROM sales_cases AS sc
LEFT JOIN case_attachments AS ca
    ON ca.attachment_key = sc.attachment_key
LEFT JOIN case_prestige_tags AS cpt
    ON cpt.sales_case_id = sc.id
LEFT JOIN prestige_taxonomy AS pt
    ON pt.id = cpt.taxonomy_id

WHERE 1 = 1
    -- 【自然语言 / 关键词】示例：用户输入「白酒行业案例」
    -- AND (
    --     sc.customer_name LIKE '%白酒%'
    --     OR sc.industry_major LIKE '%白酒%'
    --     OR sc.industry_minor LIKE '%白酒%'
    --     OR sc.project_scene LIKE '%白酒%'
    -- )

    -- 【省市区筛选】
    -- AND sc.province LIKE '%辽宁%'
    -- AND sc.city LIKE '%沈阳%'

    -- 【行业筛选】
    -- AND (sc.industry_major LIKE '%制造%' OR sc.industry_minor LIKE '%制造%')

    -- 【产品筛选】product_affiliation JSON 或 product_lines
    -- AND JSON_SEARCH(sc.raw_json, 'one', 'NAP', NULL, '$.products.product_lines[*].product_line') IS NOT NULL

    -- 【规模筛选】
    -- AND COALESCE(sc.device_count, 0) >= 1000

    -- 【知名度筛选】
    -- AND pt.label_l2 = '世界500强'

GROUP BY
    sc.id, sc.customer_name, sc.region, sc.province, sc.city,
    sc.industry_major, sc.industry_minor, sc.project_scene, sc.pain_points,
    sc.requirements, sc.solution, sc.device_count, sc.industry_prestige,
    sc.product_affiliation, sc.raw_json, sc.source_collection,
    sc.attachment_key, ca.oss_path

ORDER BY
    sc.device_count DESC                            -- 「按照规模排序」
    -- sc.id ASC                                    -- 「综合排序」

-- LIMIT 10 OFFSET 0                               -- 分页：每页条数、页码
;


-- -----------------------------------------------------------------------------
-- 查询 B：精简案例（非标准案例 Tab）— 命中后展示在卡片里
-- 数据表：non_standard_sales_cases（status = active）
-- 卡片不可点击进详情；无 PDF / OSS 链接
-- -----------------------------------------------------------------------------

SELECT
    -- ── 卡片：左上角类型角标 ──
    'nonstandard'                                  AS case_type,            -- 前端显示「精简案例」

    -- ── 卡片：标题行 ──
    (1000000 + nsc.id)                             AS case_id,              -- 对外 ID（≥1000000）
    COALESCE(nsc.customer_name, nsc.customer_query)
                                                   AS name,                 -- 客户名标题

    -- ── 卡片：客户名下合并标签行 — 地域 ──
    nsc.region                                     AS region,
    nsc.province                                   AS province,
    nsc.city                                       AS city,

    -- ── 卡片：合并标签行 — 行业 ──
    nsc.industry_major                             AS industry_major,
    nsc.industry_minor                             AS industry_minor,
    CONCAT_WS(' / ',
        NULLIF(nsc.industry_major, ''),
        NULLIF(COALESCE(nsc.industry_minor, '未分类'), '未分类')
    )                                              AS industry,             -- 如「制造业 / 其它」「未分类」

    -- ── 卡片：合并标签行 — 规模（第 3 项）──
    COALESCE(nsc.device_count, 0)                  AS scale_number,
    CASE
        WHEN COALESCE(nsc.device_count, 0) < 100 THEN '100以下'
        ELSE CONCAT(FLOOR(COALESCE(nsc.device_count, 0) / 100) * 100, '+')
    END                                            AS scale_display,        -- 如「300+」

    -- ── 卡片：合并标签行 — 知名度（第 4 项）──
    nsc.industry_prestige                          AS fame,                 -- 如「高等院校」

    -- ── 卡片：合并标签行 — 非标准属性 tags（原灰标签行，与 meta 合并）──
    -- 前端固定展示「非标准」「线索记录」+ fame / 行业
    nsc.industry_major                             AS tag_industry_major,

    -- ── 卡片：摘要段落（合并标签行下方）──
    COALESCE(
        NULLIF(TRIM(nsc.project_scene), ''),
        CONCAT(COALESCE(nsc.industry_major, '未分类'), '场景下的网络/信息化建设项目')
    )                                              AS summary,

    -- ── 卡片：产品标签行（保留原位，摘要下方单独一行）──
    nsc.product_affiliation                        AS product_affiliation,
    JSON_EXTRACT(nsc.order_raw_json, '$.products.product_lines')
                                                   AS product_lines_json,

    -- ── 筛选 / 自然语言检索 ──
    nsc.customer_name                              AS _filter_customer,
    nsc.customer_query                             AS _filter_customer_query,
    nsc.project_scene                              AS _filter_scene,
    nsc.industry_major                             AS _filter_industry_major,
    nsc.industry_minor                             AS _filter_industry_minor

FROM non_standard_sales_cases AS nsc
WHERE nsc.status = 'active'

    -- 【自然语言 / 关键词】示例：用户输入「芯片封装」
    -- AND (
    --     nsc.customer_name LIKE '%芯片封装%'
    --     OR nsc.customer_query LIKE '%芯片封装%'
    --     OR nsc.project_scene LIKE '%芯片封装%'
    --     OR nsc.industry_major LIKE '%芯片%'
    -- )

    -- 【省市区 / 行业 / 规模 / 产品】条件同查询 A，换表前缀 nsc.

ORDER BY nsc.device_count DESC
-- LIMIT 10 OFFSET 0
;
