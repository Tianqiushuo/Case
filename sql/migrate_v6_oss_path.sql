-- 附件 OSS 路径迁移：file_data 改为可空，新增 oss_path / storage_path
ALTER TABLE case_attachments
  ADD COLUMN oss_path VARCHAR(512) NULL COMMENT 'OSS完整URL' AFTER sha256,
  ADD COLUMN storage_path VARCHAR(256) NULL COMMENT 'bucket/key' AFTER oss_path;

ALTER TABLE case_attachments
  MODIFY COLUMN file_data LONGBLOB NULL COMMENT '过渡期BLOB，OSS迁移完成后可清空';
