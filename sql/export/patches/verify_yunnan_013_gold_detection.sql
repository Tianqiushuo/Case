-- 验收 SQL | 云南:013 贵金属检测人工修复 | 2026-06-23
USE `case_archiving`;

-- 1) 正文三字段
SELECT
  case_key,
  customer_name,
  project_scene AS intro,
  solution,
  LEFT(requirements, 120) AS req_head,
  pain_points
FROM sales_cases
WHERE case_key = '云南:013';

-- 2) 锚点验收（pass=1 通过）
SELECT
  case_key,
  (
    project_scene LIKE '云南黄金矿业集团贵金属检测有限公司,拥有地质实验测试甲级资质%'
    AND project_scene NOT LIKE '%案例十二%'
    AND solution = '云南黄金产业园贵金属检测基地（一期）工程项目网络、监控及综合布线系统采购安装'
    AND requirements LIKE '1、访客无法接入互联网、内部无法移动办公%'
    AND requirements LIKE '%8、网络行为溯源缺失%'
    AND (pain_points IS NULL OR pain_points = '')
  ) AS pass
FROM sales_cases
WHERE case_key = '云南:013';

-- 3) raw_json 顶层与列一致
SELECT case_key
FROM sales_cases
WHERE case_key = '云南:013'
  AND (
    JSON_UNQUOTE(JSON_EXTRACT(raw_json, '$.project_scene')) <> project_scene
    OR JSON_UNQUOTE(JSON_EXTRACT(raw_json, '$.solution')) <> solution
    OR JSON_UNQUOTE(JSON_EXTRACT(raw_json, '$.requirements')) <> requirements
  );

-- 4) 附件页码（应为 58-60，共 3 页；若 page_end=58 或 file_size 异常需 reslice）
SELECT
  attachment_key,
  page_start,
  page_end,
  file_size,
  updated_at
FROM case_attachments
WHERE attachment_key = 'att:云南:013';

-- 5) page_range 元数据
SELECT
  case_key,
  JSON_EXTRACT(raw_json, '$.page_range') AS page_range
FROM sales_cases
WHERE case_key = '云南:013';
