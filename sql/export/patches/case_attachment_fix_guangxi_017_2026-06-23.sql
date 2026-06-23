-- case_archiving 补丁 | 广西:017 华润万象城·南宁 附件
-- source: fix:guangxi_017_att | 合集「广西部分案例（教育、医疗、金融）」第26页切片
-- OSS: agent/case_pdf/20260623/6Jy1R2.pdf
-- generated: 2026-06-23

USE `case_archiving`;
SET NAMES utf8mb4;

INSERT INTO `case_attachments` (
  `attachment_key`, `mime_type`, `file_size`, `sha256`, `oss_path`, `storage_path`,
  `source_type`, `page_start`, `page_end`, `created_at`, `updated_at`
) VALUES (
  'att:广西:017',
  'application/pdf',
  3227129,
  '331aca234bf5f5071ccb6f64ebc26996e82cd42ff2c7af142fb1c930de829213',
  'https://itminio.atrust.sangfor.com/sundray-portal/agent/case_pdf/20260623/6Jy1R2.pdf',
  'agent/case_pdf/20260623/6Jy1R2.pdf',
  'mineru_sliced',
  26,
  26,
  NOW(),
  NOW()
)
ON DUPLICATE KEY UPDATE
  `mime_type` = VALUES(`mime_type`),
  `file_size` = VALUES(`file_size`),
  `sha256` = VALUES(`sha256`),
  `oss_path` = VALUES(`oss_path`),
  `storage_path` = VALUES(`storage_path`),
  `source_type` = VALUES(`source_type`),
  `page_start` = VALUES(`page_start`),
  `page_end` = VALUES(`page_end`),
  `updated_at` = NOW();

UPDATE `sales_cases`
SET
  `attachment_key` = 'att:广西:017',
  `raw_json` = JSON_SET(
    JSON_SET(`raw_json`, '$.page_range', JSON_ARRAY(26, 26)),
    '$.attachment_key', 'att:广西:017'
  ),
  `updated_at` = NOW()
WHERE `case_key` = '广西:017';

UPDATE `case_segments` cs
INNER JOIN `sales_cases` sc ON sc.segment_id = cs.id
SET cs.page_start = 26, cs.page_end = 26
WHERE sc.case_key = '广西:017';

INSERT INTO `case_field_provenance` (`sales_case_id`, `field_name`, `source`, `value_snapshot`, `created_at`)
VALUES
  (999, 'attachment_key', 'fix:guangxi_017_att', 'att:广西:017', NOW()),
  (999, 'page_range', 'fix:guangxi_017_att', '[26, 26]', NOW())
ON DUPLICATE KEY UPDATE
  `source` = VALUES(`source`),
  `value_snapshot` = VALUES(`value_snapshot`),
  `created_at` = VALUES(`created_at`);
