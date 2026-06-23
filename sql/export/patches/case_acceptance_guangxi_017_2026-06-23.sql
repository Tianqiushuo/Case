-- 验收 SQL | 广西:017 华润万象城·南宁（内容 + 附件）
-- 期望：内容来自 MinerU 第26页；附件 att:广西:017 已挂 OSS PDF（第26页切片）
-- 用法：在 case_archiving 库执行，检查最后一列 check_status 均为 PASS

USE `case_archiving`;
SET NAMES utf8mb4;

-- 1) 案例主表 + 片段页码
SELECT
  sc.id,
  sc.case_key,
  sc.customer_name,
  sc.attachment_key,
  JSON_UNQUOTE(JSON_EXTRACT(sc.raw_json, '$.attachment_key')) AS raw_attachment_key,
  JSON_EXTRACT(sc.raw_json, '$.page_range') AS raw_page_range,
  cs.id AS segment_id,
  cs.page_start,
  cs.page_end,
  LEFT(sc.project_scene, 40) AS project_scene_preview,
  CASE
    WHEN sc.case_key = '广西:017'
      AND sc.attachment_key = 'att:广西:017'
      AND JSON_UNQUOTE(JSON_EXTRACT(sc.raw_json, '$.attachment_key')) = 'att:广西:017'
      AND JSON_EXTRACT(sc.raw_json, '$.page_range') = JSON_ARRAY(26, 26)
      AND cs.page_start = 26 AND cs.page_end = 26
      AND sc.project_scene LIKE '%东盟商务区%'
      AND sc.solution = ''
      AND sc.requirements LIKE '%无线网络%'
    THEN 'PASS'
    ELSE 'FAIL'
  END AS check_status
FROM sales_cases sc
LEFT JOIN case_segments cs ON cs.id = sc.segment_id
WHERE sc.case_key = '广西:017';

-- 2) 附件表
SELECT
  ca.attachment_key,
  ca.mime_type,
  ca.file_size,
  ca.sha256,
  ca.oss_path,
  ca.storage_path,
  ca.source_type,
  ca.page_start,
  ca.page_end,
  CASE
    WHEN ca.attachment_key = 'att:广西:017'
      AND ca.mime_type = 'application/pdf'
      AND ca.file_size = 3227129
      AND ca.sha256 = '331aca234bf5f5071ccb6f64ebc26996e82cd42ff2c7af142fb1c930de829213'
      AND ca.storage_path = 'agent/case_pdf/20260623/6Jy1R2.pdf'
      AND ca.oss_path LIKE '%/agent/case_pdf/20260623/6Jy1R2.pdf'
      AND ca.source_type = 'mineru_sliced'
      AND ca.page_start = 26 AND ca.page_end = 26
      AND ca.oss_path IS NOT NULL AND ca.oss_path <> ''
    THEN 'PASS'
    ELSE 'FAIL'
  END AS check_status
FROM case_attachments ca
WHERE ca.attachment_key = 'att:广西:017';

-- 3) 溯源（内容 + 附件）
SELECT
  cfp.field_name,
  cfp.source,
  LEFT(cfp.value_snapshot, 60) AS value_preview,
  CASE
    WHEN cfp.field_name = 'project_scene' AND cfp.source = 'fix:guangxi_017_huarun' THEN 'PASS'
    WHEN cfp.field_name = 'requirements' AND cfp.source = 'fix:guangxi_017_huarun' THEN 'PASS'
    WHEN cfp.field_name = 'solution' AND cfp.source = 'fix:guangxi_017_huarun' THEN 'PASS'
    WHEN cfp.field_name = 'pain_points' AND cfp.source = 'fix:guangxi_017_huarun' THEN 'PASS'
    WHEN cfp.field_name = 'attachment_key' AND cfp.source = 'fix:guangxi_017_att' THEN 'PASS'
    WHEN cfp.field_name = 'page_range' AND cfp.source = 'fix:guangxi_017_att' THEN 'PASS'
    ELSE 'FAIL'
  END AS check_status
FROM case_field_provenance cfp
WHERE cfp.sales_case_id = 999
  AND cfp.field_name IN (
    'project_scene', 'requirements', 'solution', 'pain_points',
    'attachment_key', 'page_range'
  )
ORDER BY cfp.field_name;

-- 4) 汇总（应返回 0 行 = 全部通过）
SELECT 'content_attachment_integrity' AS suite, issue
FROM (
  SELECT 'missing_attachment_row' AS issue
  FROM DUAL
  WHERE NOT EXISTS (
    SELECT 1 FROM case_attachments WHERE attachment_key = 'att:广西:017'
  )
  UNION ALL
  SELECT 'sales_case_attachment_key_null'
  FROM DUAL
  WHERE EXISTS (
    SELECT 1 FROM sales_cases
    WHERE case_key = '广西:017' AND (attachment_key IS NULL OR attachment_key <> 'att:广西:017')
  )
  UNION ALL
  SELECT 'segment_page_not_26'
  FROM DUAL
  WHERE EXISTS (
    SELECT 1
    FROM sales_cases sc
    JOIN case_segments cs ON cs.id = sc.segment_id
    WHERE sc.case_key = '广西:017' AND (cs.page_start <> 26 OR cs.page_end <> 26)
  )
  UNION ALL
  SELECT 'content_still_archival_blob'
  FROM DUAL
  WHERE EXISTS (
    SELECT 1 FROM sales_cases
    WHERE case_key = '广西:017'
      AND (
        project_scene LIKE '%序号：017%'
        OR requirements LIKE '%序号%017%'
        OR solution LIKE '%深信服 CRM%'
      )
  )
  UNION ALL
  SELECT 'provenance_source_too_long'
  FROM DUAL
  WHERE EXISTS (
    SELECT 1 FROM case_field_provenance
    WHERE sales_case_id = 999
      AND field_name IN ('attachment_key', 'page_range')
      AND CHAR_LENGTH(source) > 32
  )
) t;
