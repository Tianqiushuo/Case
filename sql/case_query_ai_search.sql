-- =============================================================================
-- AI / Agent Skill — 标准案例智能检索（完整单条 SQL，可直接在 MySQL 执行）
-- 数据库：case_archiving
-- 对齐：POST /api/cases/search（type=standard, query_active=true）
--       POST /api/cases/agent/search
-- 文件路径：dw_api/sql/case_query_ai_search.sql
-- =============================================================================
--
-- 【使用方式】
--   1. 修改下方「参数区」中的 @变量（不需要的条件保持 NULL）
--   2. 整段复制到 MySQL 客户端执行（含参数区 + SELECT）
--   3. Agent Skill 将自然语言解析为各 @变量后，拼入同结构 SQL 或使用预编译参数
--
-- 【语义槽 → 参数映射】
--   省份           @province_core     仅匹配 province 列，不用 region 办事处（如「河南区」）
--   城市           @city_like
--   行业关键词     @industry_like     匹配 major / minor / detail
--   产品大类/小类  @product_filter    匹配 product_affiliation JSON 的 major 或 minor
--   设备数下限     @device_min
--   设备数上限     @device_max
--   规模档位       @scale_bucket      100以下 | 100-500 | 500-1000 | 1000以上 | NULL
--   知名度 L2      @prestige_l2       如 985、世界500强、三甲（JOIN prestige_taxonomy.label_l2）
--   知名度领域     @prestige_domain   如 教育、医疗、企业制造（可选，与 L2 组合）
--   客户名         @customer_like
--   自然语言关键词 @keyword           客户名/场景/行业/需求/方案 LIKE（与线上一致）
--   排序           @sort_by           default | device_count
--   分页           改写末尾 LIMIT n OFFSET m（MySQL 不支持 LIMIT 用 @变量）
--
-- 【示例：985高校案例有哪些？】
--   SET @prestige_l2 = '985';
--   SET @prestige_domain = '教育';
--   其余保持 NULL，末尾 LIMIT 10 OFFSET 0
--
-- 【示例：河南 + 接入交换机】
--   SET @province_core = '河南';
--   SET @product_filter = '接入交换机';
--
-- =============================================================================


-- ======================== 参数区（Agent 填槽） ========================
SET @province_core    = NULL;          -- 例：'河南'（不要带「省」也可）
SET @city_like        = NULL;          -- 例：'郑州'
SET @industry_like    = NULL;          -- 例：'教育' / '高校'
SET @product_filter   = NULL;          -- 例：'接入交换机' / 'Wi-Fi 6放装AP' / '智感接入交换机'
SET @device_min       = NULL;          -- 例：5000（5000颗以上AP）
SET @device_max       = NULL;
SET @scale_bucket     = NULL;          -- '100以下' | '100-500' | '500-1000' | '1000以上'
SET @prestige_l2      = NULL;          -- 例：'985' / '世界500强' / '三甲'
SET @prestige_domain  = NULL;          -- 例：'教育'（与 @prestige_l2 同时用时更精确）
SET @customer_like    = NULL;
SET @keyword          = NULL;          -- 自然语言全文检索（与 API smart search 列一致）
SET @sort_by          = 'default';     -- 'default' | 'device_count'


-- ======================== 完整查询（列表 + 总条数一次返回） ========================
SELECT
    sc.id                                          AS case_id,
    sc.id                                          AS public_id,
    'standard'                                     AS case_type,

    sc.case_key,
    sc.case_index,
    sc.source_collection,
    sc.region,

    sc.customer_name,
    sc.registered_company_name,

    sc.province,
    sc.city,
    sc.district,

    sc.industry_major,
    sc.industry_minor,
    sc.industry_detail,
    CONCAT_WS(' / ', NULLIF(sc.industry_major, ''), NULLIF(sc.industry_minor, ''))
                                                   AS industry_display,

    sc.project_scene,
    sc.pain_points,
    sc.requirements,
    sc.solution,

    sc.project_time,
    sc.total_amount,
    COALESCE(
        sc.device_count,
        CAST(JSON_UNQUOTE(JSON_EXTRACT(sc.raw_json, '$.device_count')) AS UNSIGNED),
        0
    )                                              AS device_count,

    sc.industry_prestige,
    sc.product_affiliation,
    JSON_EXTRACT(sc.raw_json, '$.products.product_lines')
                                                   AS product_lines_json,
    JSON_EXTRACT(sc.raw_json, '$.products.product_models')
                                                   AS product_models_json,
    JSON_UNQUOTE(JSON_EXTRACT(sc.raw_json, '$.products.device_count_total'))
                                                   AS device_count_from_json,

    sc.attachment_key,
    ca.oss_path                                    AS attachment_url,
    (ca.oss_path IS NOT NULL)                      AS has_attachment,

    cs.page_start                                  AS segment_page_start,
    cs.page_end                                    AS segment_page_end,

    GROUP_CONCAT(DISTINCT pt.label_l2 ORDER BY pt.sort_order SEPARATOR '、')
                                                   AS prestige_labels_l2,
    GROUP_CONCAT(DISTINCT pt.domain_l1 ORDER BY pt.domain_l1 SEPARATOR '、')
                                                   AS prestige_domains_l1,
    GROUP_CONCAT(DISTINCT pt.tag_code ORDER BY pt.tag_code SEPARATOR ',')
                                                   AS prestige_tag_codes,

    sc.created_at,
    sc.updated_at,

    COUNT(*) OVER()                                AS total_count

FROM sales_cases AS sc

LEFT JOIN case_segments AS cs
    ON cs.id = sc.segment_id

LEFT JOIN case_attachments AS ca
    ON ca.attachment_key = sc.attachment_key

LEFT JOIN case_prestige_tags AS cpt
    ON cpt.sales_case_id = sc.id

LEFT JOIN prestige_taxonomy AS pt
    ON pt.id = cpt.taxonomy_id

WHERE 1 = 1

    -- 省份（与 case_search._province_filter 一致：只筛 province，不筛 region）
    AND (
        @province_core IS NULL
        OR sc.province = @province_core
        OR sc.province = CONCAT(@province_core, '省')
        OR sc.province = CONCAT(@province_core, '自治区')
        OR sc.province = CONCAT(@province_core, '市')
        OR sc.province LIKE CONCAT(@province_core, '省', '%')
        OR sc.province LIKE CONCAT(@province_core, '自治区', '%')
    )

    -- 城市
    AND (
        @city_like IS NULL
        OR sc.city LIKE CONCAT('%', @city_like, '%')
    )

    -- 行业
    AND (
        @industry_like IS NULL
        OR sc.industry_major LIKE CONCAT('%', @industry_like, '%')
        OR sc.industry_minor LIKE CONCAT('%', @industry_like, '%')
        OR sc.industry_detail LIKE CONCAT('%', @industry_like, '%')
    )

    -- 产品大类 / 小类（product_affiliation JSON，与线上一致）
    AND (
        @product_filter IS NULL
        OR CAST(sc.product_affiliation AS CHAR) LIKE CONCAT('%"major": "', @product_filter, '"%')
        OR CAST(sc.product_affiliation AS CHAR) LIKE CONCAT('%"major":"', @product_filter, '"%')
        OR CAST(sc.product_affiliation AS CHAR) LIKE CONCAT('%"minor": "', @product_filter, '"%')
        OR CAST(sc.product_affiliation AS CHAR) LIKE CONCAT('%"minor":"', @product_filter, '"%')
    )

    -- 设备规模数值
    AND (
        @device_min IS NULL
        OR COALESCE(sc.device_count, 0) >= @device_min
    )
    AND (
        @device_max IS NULL
        OR COALESCE(sc.device_count, 0) <= @device_max
    )

    -- 规模档位（与前端 scale_options 一致）
    AND (
        @scale_bucket IS NULL
        OR (@scale_bucket = '100以下'   AND COALESCE(sc.device_count, 0) < 100)
        OR (@scale_bucket = '100-500'   AND COALESCE(sc.device_count, 0) BETWEEN 100 AND 500)
        OR (@scale_bucket = '500-1000'  AND COALESCE(sc.device_count, 0) BETWEEN 501 AND 1000)
        OR (@scale_bucket = '1000以上'  AND COALESCE(sc.device_count, 0) > 1000)
    )

    -- 知名度（受控词表 JOIN；985高校 等应走 label_l2，不要只靠 keyword）
    AND (
        @prestige_l2 IS NULL
        OR EXISTS (
            SELECT 1
            FROM case_prestige_tags AS cpt2
            INNER JOIN prestige_taxonomy AS pt2 ON pt2.id = cpt2.taxonomy_id
            WHERE cpt2.sales_case_id = sc.id
              AND pt2.label_l2 = @prestige_l2
              AND (@prestige_domain IS NULL OR pt2.domain_l1 = @prestige_domain)
        )
    )

    -- 客户名
    AND (
        @customer_like IS NULL
        OR sc.customer_name LIKE CONCAT('%', @customer_like, '%')
    )

    -- 自然语言关键词（与 API query_active 检索列一致）
    AND (
        @keyword IS NULL
        OR sc.customer_name   LIKE CONCAT('%', @keyword, '%')
        OR sc.project_scene   LIKE CONCAT('%', @keyword, '%')
        OR sc.industry_major  LIKE CONCAT('%', @keyword, '%')
        OR sc.industry_minor  LIKE CONCAT('%', @keyword, '%')
        OR sc.requirements    LIKE CONCAT('%', @keyword, '%')
        OR sc.solution        LIKE CONCAT('%', @keyword, '%')
    )

GROUP BY
    sc.id, sc.case_key, sc.case_index, sc.customer_name, sc.registered_company_name,
    sc.region, sc.province, sc.city, sc.district,
    sc.industry_major, sc.industry_minor, sc.industry_detail,
    sc.project_scene, sc.pain_points, sc.requirements, sc.solution,
    sc.project_time, sc.total_amount, sc.device_count, sc.industry_prestige,
    sc.product_affiliation, sc.source_collection, sc.attachment_key,
    sc.created_at, sc.updated_at, sc.raw_json,
    cs.page_start, cs.page_end,
    ca.oss_path

ORDER BY
    CASE WHEN @sort_by = 'device_count'
         THEN COALESCE(sc.device_count, 0) END DESC,
    sc.id ASC

LIMIT 10 OFFSET 0
;
