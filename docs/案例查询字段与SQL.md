# 案例查询字段清单与完整 SQL

> 供 Skill / 查询接口同事对齐。数据库：`case_archiving`  
> 依据：`dw_plan/sql/schema.sql`、`dw_api` `CaseItem`、前端筛选与详情展示。

---

## 1. 字段分层

### 1.1 可筛选（WHERE / HAVING）

| 语义 | 物理来源 | 类型 | 常用算子 | 说明 |
|------|----------|------|----------|------|
| 案例类型 | 表选择 | enum | `=` | `sales_cases` = 标准；`non_standard_sales_cases` + `status='active'` = 非标准 |
| 客户名 | `customer_name` | VARCHAR | `LIKE` | 非标准另可用 `customer_query` |
| 省份 | `province` | VARCHAR | `LIKE` / `IN` | 展示名可能经 `source_collection` 修正，库内以列为准 |
| 城市 | `city` | VARCHAR | `LIKE` / `IN` | 同上 |
| 区县 | `district` | VARCHAR | `LIKE` | 辅助地域 |
| 合集区域 | `region` | VARCHAR | `=` | 华北/东北/安徽等 |
| 大行业 | `industry_major` | VARCHAR | `=` / `IN` / `LIKE` | 如 金融、医疗 |
| 小行业 | `industry_minor` | VARCHAR | `=` / `IN` / `LIKE` | 如 银行、高教 |
| 行业明细 | `industry_detail` | VARCHAR | `LIKE` | 含 `\` 或 `/` 路径 |
| 设备规模 | `device_count` | INT | `>=` / `<=` / `BETWEEN` | 档位见 §1.4 |
| 产品归属 | `product_affiliation` | JSON | `JSON_CONTAINS` / `LIKE` | `[{"major":"无线","minor":"NAP"},...]` |
| 产品线（原始） | `raw_json`→`$.products.product_lines` | JSON | `JSON_SEARCH` | 标准案例订单明细 |
| 产品型号 | `raw_json`→`$.products.product_models` | JSON | `JSON_SEARCH` | 同上 |
| 知名度 L2 | `case_prestige_tags` + `prestige_taxonomy.label_l2` | JOIN | `IN` | 如 世界500强、三甲 |
| 知名度领域 | `prestige_taxonomy.domain_l1` | JOIN | `IN` | 医疗/教育/金融… |
| 知名度原文 | `industry_prestige` | VARCHAR | `LIKE` | LLM 原始标签串 |
| 项目场景 | `project_scene` | TEXT | `LIKE` | 自然语言全文 |
| 痛点/需求/方案 | `pain_points` / `requirements` / `solution` | TEXT | `LIKE` | 自然语言全文 |
| 成交金额 | `total_amount` | DECIMAL | `>=` / `<=` | 可选筛选 |
| 项目时间 | `project_time` | VARCHAR | `LIKE` | 可选筛选 |
| 来源合集 | `source_collection` | VARCHAR | `=` / `LIKE` | 标准案例 |
| 是否有 PDF | `attachment_key IS NOT NULL` | — | 存在性 | 仅标准案例 |
| 案例键 | `case_key` / `adhoc_key` | VARCHAR | `=` | 幂等、溯源 |

### 1.2 列表卡片展示（SELECT，分页）

| API/前端字段 | 主要来源 | 备注 |
|--------------|----------|------|
| `id` | `id` | 标准=行 id；非标准= `1000000 + id`（应用层编码） |
| `name` | `customer_name` | 非标准 fallback `customer_query` |
| `type` | 常量 | `standard` / `nonstandard` |
| `province` / `city` / `region` | `province`,`city`,`region`,`source_collection` | 部分需应用层 `resolve_display_region` |
| `industry` | `industry_major`,`industry_minor`,`industry_detail` | 拼接为 `大 / 小` |
| `product` | `raw_json.products` 或 `product_affiliation` | 应用层 `extract_product` |
| `scale_number` | `device_count` 或 `raw_json.device_count` | |
| `fame` | `industry_prestige` / `raw_json.prestige_tags_l2` / JOIN 知名度表 | |
| `image_ready` | `attachment_key IS NOT NULL` | 非标准恒 false |
| `summary` | `project_scene` → fallback `pain_points` | |
| `tags` | 知名度 + 行业 | 应用层组装 |
| `source` | `source_collection` / `order_api_source` | |
| `updated_at` | `updated_at` | |
| `product_affiliation` | `product_affiliation` | JSON 数组 |

### 1.3 详情抽屉（GET by id，在列表字段基础上增加）

| 字段 | 来源 |
|------|------|
| `project_background` | `requirements`/`solution` 提取或 `project_scene` |
| `requirements` | `requirements`（经内容清洗） |
| `solution` | `solution`（经内容清洗） |
| `value` | `pain_points` 效果段（经内容清洗） |
| PDF 预览 | `case_attachments`：`mime_type`,`file_size`,`oss_path`,`page_start`,`page_end` |

### 1.4 规模档位（与前端 `scale_options` 一致）

| 档位 | SQL 条件（`device_count`） |
|------|---------------------------|
| 100个以下 | `< 100` |
| 100-500个 | `BETWEEN 100 AND 500` |
| 500-1000个 | `> 500 AND <= 1000` |
| 1000个以上 | `> 1000` |

### 1.5 不建议对 Agent 开放的列

| 列 | 原因 |
|----|------|
| `registered_company_credit_code` | 涉敏 |
| `case_attachments.file_data` | 体积大，走附件接口 |
| `order_raw_json` / 完整 `raw_json` | 含订单原始响应，列表查询勿 SELECT |

列表/搜索 SQL 可带 `raw_json` 仅当后端需要解析产品；Agent 侧建议只暴露 §1.1 白名单列。

---

## 2. 完整 SQL — 标准案例（含关联表全部业务字段）

```sql
-- =============================================================================
-- 标准销售案例：全字段查询（列表 + 详情 + 筛选所需）
-- 参数示例：:province_like, :city_like, :industry_like, :device_min, :device_max,
--           :product_json, :prestige_l2, :keyword, :limit, :offset
-- =============================================================================

SELECT
    sc.id                                          AS case_id,
    'standard'                                     AS case_type,
    sc.case_key,
    sc.case_index,
    sc.customer_name,
    sc.registered_company_name,
    sc.region,
    sc.province,
    sc.city,
    sc.district,
    sc.industry_major,
    sc.industry_minor,
    sc.industry_detail,
    CONCAT_WS(' / ',
        NULLIF(sc.industry_major, ''),
        NULLIF(sc.industry_minor, '')
    )                                              AS industry_display,
    sc.project_scene,
    sc.pain_points,
    sc.requirements,
    sc.solution,
    sc.project_time,
    sc.total_amount,
    COALESCE(sc.device_count, CAST(JSON_UNQUOTE(JSON_EXTRACT(sc.raw_json, '$.device_count')) AS UNSIGNED), 0)
                                                   AS device_count,
    sc.industry_prestige,
    sc.product_affiliation,
    sc.source_collection,
    sc.attachment_key,
    (sc.attachment_key IS NOT NULL)                AS has_attachment,
    sc.review_flag,
    sc.created_at,
    sc.updated_at,

    -- 原始 JSON（后端解析产品/知名度；Agent 查询可不返回）
    sc.raw_json,

    -- 产品线摘要（便于 SQL 层筛选/展示，自 raw_json 提取）
    JSON_EXTRACT(sc.raw_json, '$.products.product_lines')   AS product_lines_json,
    JSON_EXTRACT(sc.raw_json, '$.products.product_models')  AS product_models_json,
    JSON_UNQUOTE(JSON_EXTRACT(sc.raw_json, '$.products.device_count_total'))
                                                   AS device_count_from_json,

    -- 分段溯源
    cs.id                                          AS segment_id,
    cs.page_start                                  AS segment_page_start,
    cs.page_end                                    AS segment_page_end,
    cs.customer_guess                              AS segment_customer_guess,

    -- 附件元数据（不含 BLOB）
    ca.id                                          AS attachment_id,
    ca.mime_type                                   AS attachment_mime,
    ca.file_size                                   AS attachment_size,
    ca.sha256                                      AS attachment_sha256,
    ca.oss_path                                    AS attachment_oss_path,
    ca.storage_path                                AS attachment_storage_path,
    ca.source_type                                 AS attachment_source_type,
    ca.page_start                                  AS attachment_page_start,
    ca.page_end                                    AS attachment_page_end,

    -- 知名度 L2 标签（聚合）
    GROUP_CONCAT(DISTINCT pt.label_l2 ORDER BY pt.sort_order SEPARATOR '、')
                                                   AS prestige_labels_l2,
    GROUP_CONCAT(DISTINCT pt.domain_l1 ORDER BY pt.domain_l1 SEPARATOR '、')
                                                   AS prestige_domains_l1,
    GROUP_CONCAT(DISTINCT pt.tag_code ORDER BY pt.tag_code SEPARATOR ',')
                                                   AS prestige_tag_codes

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
    -- 地域
    AND (:province_like IS NULL OR sc.province LIKE CONCAT('%', :province_like, '%'))
    AND (:city_like IS NULL OR sc.city LIKE CONCAT('%', :city_like, '%'))
    AND (:region IS NULL OR sc.region = :region)

    -- 行业
    AND (:industry_like IS NULL OR sc.industry_major LIKE CONCAT('%', :industry_like, '%')
         OR sc.industry_minor LIKE CONCAT('%', :industry_like, '%')
         OR sc.industry_detail LIKE CONCAT('%', :industry_like, '%'))

    -- 规模
    AND (:device_min IS NULL OR COALESCE(sc.device_count, 0) >= :device_min)
    AND (:device_max IS NULL OR COALESCE(sc.device_count, 0) <= :device_max)

    -- 产品归属 JSON（示例：minor 含 NAP）
    AND (:product_json IS NULL OR JSON_CONTAINS(sc.product_affiliation, :product_json, '$'))

    -- 产品线 JSON 搜索（示例：搜 product_line 含 NAP）
    AND (:product_line_like IS NULL OR JSON_SEARCH(
            sc.raw_json, 'one', CONCAT('%', :product_line_like, '%'), NULL,
            '$.products.product_lines[*].product_line'
         ) IS NOT NULL)

    -- 知名度 L2
    AND (:prestige_l2 IS NULL OR pt.label_l2 = :prestige_l2)

    -- 客户名 / 自然语言关键词
    AND (:customer_like IS NULL OR sc.customer_name LIKE CONCAT('%', :customer_like, '%'))
    AND (:keyword IS NULL OR (
            sc.customer_name LIKE CONCAT('%', :keyword, '%')
         OR sc.project_scene LIKE CONCAT('%', :keyword, '%')
         OR sc.pain_points LIKE CONCAT('%', :keyword, '%')
         OR sc.requirements LIKE CONCAT('%', :keyword, '%')
         OR sc.solution LIKE CONCAT('%', :keyword, '%')
         OR sc.industry_major LIKE CONCAT('%', :keyword, '%')
         OR sc.industry_minor LIKE CONCAT('%', :keyword, '%')
    ))

GROUP BY
    sc.id, sc.case_key, sc.case_index, sc.customer_name, sc.registered_company_name,
    sc.region, sc.province, sc.city, sc.district,
    sc.industry_major, sc.industry_minor, sc.industry_detail,
    sc.project_scene, sc.pain_points, sc.requirements, sc.solution,
    sc.project_time, sc.total_amount, sc.device_count, sc.industry_prestige,
    sc.product_affiliation, sc.source_collection, sc.attachment_key,
    sc.review_flag, sc.created_at, sc.updated_at, sc.raw_json,
    cs.id, cs.page_start, cs.page_end, cs.customer_guess,
    ca.id, ca.mime_type, ca.file_size, ca.sha256, ca.oss_path, ca.storage_path,
    ca.source_type, ca.page_start, ca.page_end

ORDER BY
    CASE WHEN :sort_by = 'device_count' THEN COALESCE(sc.device_count, 0) END DESC,
    sc.id ASC

LIMIT :limit OFFSET :offset;
```

---

## 3. 完整 SQL — 非标准案例

```sql
-- =============================================================================
-- 非标准销售案例：全字段查询
-- 仅 status = 'active'；无 attachment / segment
-- 对外 id = 1000000 + id（应用层 public_id）
-- =============================================================================

SELECT
    nsc.id                                         AS case_id,
    (1000000 + nsc.id)                             AS public_id,
    'nonstandard'                                  AS case_type,
    nsc.adhoc_key,
    nsc.customer_query,
    nsc.customer_name,
    nsc.registered_company_name,
    nsc.region,
    nsc.province,
    nsc.city,
    nsc.district,
    nsc.industry_major,
    nsc.industry_minor,
    nsc.industry_detail,
    CONCAT_WS(' / ',
        NULLIF(nsc.industry_major, ''),
        NULLIF(nsc.industry_minor, '')
    )                                              AS industry_display,
    nsc.project_scene,
    nsc.pain_points,
    nsc.requirements,
    nsc.solution,
    nsc.project_time,
    nsc.total_amount,
    COALESCE(nsc.device_count, 0)                  AS device_count,
    nsc.industry_prestige,
    nsc.product_affiliation,
    nsc.order_api_source                           AS source_collection,
    FALSE                                          AS has_attachment,
    nsc.status,
    nsc.superseded_by_case_key,
    nsc.matched_sales_case_id,
    nsc.created_at,
    nsc.updated_at,

    -- 订单与 AI 原始（详情用；列表查询可不 SELECT）
    nsc.order_raw_json,
    nsc.ai_raw_json,

    JSON_EXTRACT(nsc.order_raw_json, '$.products.product_lines')  AS product_lines_json,
    JSON_EXTRACT(nsc.order_raw_json, '$.products.product_models') AS product_models_json

FROM non_standard_sales_cases AS nsc

WHERE nsc.status = 'active'
    AND (:province_like IS NULL OR nsc.province LIKE CONCAT('%', :province_like, '%'))
    AND (:city_like IS NULL OR nsc.city LIKE CONCAT('%', :city_like, '%'))
    AND (:region IS NULL OR nsc.region = :region)
    AND (:industry_like IS NULL OR nsc.industry_major LIKE CONCAT('%', :industry_like, '%')
         OR nsc.industry_minor LIKE CONCAT('%', :industry_like, '%')
         OR nsc.industry_detail LIKE CONCAT('%', :industry_like, '%'))
    AND (:device_min IS NULL OR COALESCE(nsc.device_count, 0) >= :device_min)
    AND (:device_max IS NULL OR COALESCE(nsc.device_count, 0) <= :device_max)
    AND (:product_json IS NULL OR JSON_CONTAINS(nsc.product_affiliation, :product_json, '$'))
    AND (:customer_like IS NULL OR nsc.customer_name LIKE CONCAT('%', :customer_like, '%')
         OR nsc.customer_query LIKE CONCAT('%', :customer_like, '%'))
    AND (:keyword IS NULL OR (
            COALESCE(nsc.customer_name, nsc.customer_query) LIKE CONCAT('%', :keyword, '%')
         OR nsc.project_scene LIKE CONCAT('%', :keyword, '%')
         OR nsc.industry_major LIKE CONCAT('%', :keyword, '%')
         OR nsc.industry_minor LIKE CONCAT('%', :keyword, '%')
    ))

ORDER BY
    CASE WHEN :sort_by = 'device_count' THEN COALESCE(nsc.device_count, 0) END DESC,
    nsc.id ASC

LIMIT :limit OFFSET :offset;
```

---

## 4. 计数查询（分页 total）

```sql
-- 标准案例匹配总数（知名度筛选需 JOIN 时与主查询条件一致）
SELECT COUNT(DISTINCT sc.id) AS total
FROM sales_cases AS sc
LEFT JOIN case_prestige_tags AS cpt ON cpt.sales_case_id = sc.id
LEFT JOIN prestige_taxonomy AS pt ON pt.id = cpt.taxonomy_id
WHERE 1 = 1
    -- 与 §2 WHERE 相同条件
;

SELECT COUNT(*) AS total
FROM non_standard_sales_cases AS nsc
WHERE nsc.status = 'active'
    -- 与 §3 WHERE 相同条件
;
```

---

## 5. 单条详情（按 id）

```sql
-- 标准案例 by id
SELECT sc.*, ca.mime_type, ca.file_size, ca.oss_path, ca.storage_path,
       ca.page_start AS att_page_start, ca.page_end AS att_page_end
FROM sales_cases sc
LEFT JOIN case_attachments ca ON ca.attachment_key = sc.attachment_key
WHERE sc.id = :case_id;

-- 非标准 by id（应用层 id >= 1000000 时减偏移）
SELECT * FROM non_standard_sales_cases
WHERE id = :db_id AND status = 'active';
```

---

## 6. 建议索引（Skill 高频条件）

```sql
-- 若尚未存在，供 DBA 评审
CREATE INDEX idx_sc_province_city ON sales_cases (province, city);
CREATE INDEX idx_sc_industry ON sales_cases (industry_major, industry_minor);
CREATE INDEX idx_sc_device_count ON sales_cases (device_count);
CREATE INDEX idx_sc_region ON sales_cases (region);
CREATE INDEX idx_nsc_status_province ON non_standard_sales_cases (status, province, city);
CREATE INDEX idx_nsc_industry ON non_standard_sales_cases (industry_major, industry_minor);
CREATE INDEX idx_nsc_device_count ON non_standard_sales_cases (device_count);
```

---

## 7. 与 Skill 映射的对应关系

| Skill 语义槽 | 映射到 SQL 参数 |
|--------------|-----------------|
| `provinces[]` | `:province_like` 或 `IN (...)` |
| `cities[]` | `:city_like` |
| `industry[]` | `:industry_like` |
| `product[]` | `:product_json` 或 `:product_line_like` |
| `scale_min` / `scale_max` | `:device_min` / `:device_max` |
| `scale[]` 档位 | 转换为 device_count 区间 |
| 知名度「世界500强」 | `:prestige_l2` + JOIN |
| 自然语言 `query` | `:keyword` |
| `customer_name_like` | `:customer_like` |

应用层仍在 SQL 之后做的加工（Skill 无需重复）：`resolve_display_region`、`resolve_case_content`（方案/效果清洗）、`public_id` 编码。
