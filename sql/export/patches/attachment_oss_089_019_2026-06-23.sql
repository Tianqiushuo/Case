-- 附件 OSS 链接同步（开发/线上共用 MinIO）
-- 案例：总部:089、新疆:019
-- 执行前请确认 attachment_key 与线上一致

UPDATE case_attachments
SET
  oss_path = 'https://itminio.atrust.sangfor.com/sundray-portal/agent/case_pdf/20260623/mmC9hW.pdf',
  storage_path = 'agent/case_pdf/20260623/mmC9hW.pdf',
  file_size = 622887,
  sha256 = 'dec8c065cedbdcaf1a1edf7fd359cf0e19a57f6aa258eb32eb1257d24024c868',
  page_start = 1,
  page_end = 4,
  updated_at = NOW()
WHERE attachment_key = 'att:总部:089';

UPDATE case_segments cs
INNER JOIN sales_cases sc ON sc.segment_id = cs.id
SET cs.page_start = 1, cs.page_end = 4
WHERE sc.case_key = '总部:089';

UPDATE sales_cases
SET
  raw_json = JSON_SET(raw_json, '$.page_range', JSON_ARRAY(1, 4)),
  updated_at = NOW()
WHERE case_key = '总部:089';

UPDATE case_attachments
SET
  oss_path = 'https://itminio.atrust.sangfor.com/sundray-portal/agent/case_pdf/20260623/X6Ih4Y.pdf',
  storage_path = 'agent/case_pdf/20260623/X6Ih4Y.pdf',
  file_size = 451372,
  sha256 = '8aeab43fbf5f85a459aca61e618ee3244c10fbc021d30b89ee3c1ab102befa23',
  page_start = 1,
  page_end = 4,
  updated_at = NOW()
WHERE attachment_key = 'att:新疆:019';

UPDATE case_segments cs
INNER JOIN sales_cases sc ON sc.segment_id = cs.id
SET cs.page_start = 1, cs.page_end = 4
WHERE sc.case_key = '新疆:019';

UPDATE sales_cases
SET
  raw_json = JSON_SET(raw_json, '$.page_range', JSON_ARRAY(1, 4)),
  updated_at = NOW()
WHERE case_key = '新疆:019';
