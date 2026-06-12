-- ============================================================
-- case_archiving 增量 DDL（不删表、不丢数据）
-- 用法: 服务器已有旧版 case_archiving 时在 Navicat 运行本脚本
-- 若已执行过 01_ddl.sql 全量重建，可跳过本文件
-- 执行顺序: 02_incremental_ddl.sql -> 03_incremental_case_attachments_oss.sql
-- ============================================================

CREATE DATABASE IF NOT EXISTS `case_archiving`
  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE `case_archiving`;

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

-- ---------- v3: non_standard_sales_cases ----------
CREATE TABLE IF NOT EXISTS `non_standard_sales_cases` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `adhoc_key` varchar(128) NOT NULL COMMENT '全局唯一键',
  `customer_query` varchar(255) NOT NULL COMMENT '用户查询输入',
  `customer_name` varchar(255) DEFAULT NULL,
  `registered_company_name` varchar(255) DEFAULT NULL,
  `registered_company_credit_code` varchar(32) DEFAULT NULL,
  `region` varchar(32) DEFAULT NULL,
  `province` varchar(64) DEFAULT NULL,
  `city` varchar(64) DEFAULT NULL,
  `district` varchar(64) DEFAULT NULL,
  `industry_detail` varchar(128) DEFAULT NULL,
  `industry_major` varchar(64) DEFAULT NULL,
  `industry_minor` varchar(64) DEFAULT NULL,
  `project_scene` text,
  `pain_points` text,
  `requirements` text,
  `solution` text,
  `project_time` varchar(64) DEFAULT NULL,
  `total_amount` decimal(18,2) DEFAULT NULL,
  `device_count` int DEFAULT NULL,
  `industry_prestige` varchar(512) DEFAULT NULL,
  `product_affiliation` json DEFAULT NULL COMMENT '产品归属（JSON 数组：{major:产品大类, minor:产品小类}）',
  `order_api_source` varchar(32) NOT NULL DEFAULT 'api:sangfor_customer',
  `order_raw_json` json NOT NULL,
  `ai_raw_json` json DEFAULT NULL,
  `status` varchar(32) NOT NULL DEFAULT 'active',
  `superseded_by_case_key` varchar(128) DEFAULT NULL,
  `matched_sales_case_id` bigint DEFAULT NULL,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_adhoc_key` (`adhoc_key`),
  KEY `idx_customer_query` (`customer_query`(64)),
  KEY `idx_status` (`status`),
  KEY `matched_sales_case_id` (`matched_sales_case_id`),
  CONSTRAINT `non_standard_sales_cases_ibfk_1` FOREIGN KEY (`matched_sales_case_id`) REFERENCES `sales_cases` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------- v6: case_attachments OSS 列（幂等） ----------
DROP PROCEDURE IF EXISTS `_ca_add_col_if_missing`;
DELIMITER $$
CREATE PROCEDURE `_ca_add_col_if_missing`(
  IN p_table VARCHAR(64),
  IN p_column VARCHAR(64),
  IN p_alter_clause TEXT
)
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = p_table
      AND COLUMN_NAME = p_column
  ) THEN
    SET @sql = CONCAT('ALTER TABLE `', p_table, '` ', p_alter_clause);
    PREPARE stmt FROM @sql;
    EXECUTE stmt;
    DEALLOCATE PREPARE stmt;
  END IF;
END$$
DELIMITER ;

CALL `_ca_add_col_if_missing`(
  'case_attachments', 'oss_path',
  'ADD COLUMN `oss_path` varchar(512) DEFAULT NULL COMMENT ''OSS完整URL'' AFTER `sha256`'
);
CALL `_ca_add_col_if_missing`(
  'case_attachments', 'storage_path',
  'ADD COLUMN `storage_path` varchar(256) DEFAULT NULL COMMENT ''bucket/key'' AFTER `oss_path`'
);

ALTER TABLE `case_attachments`
  MODIFY COLUMN `file_data` longblob NULL COMMENT '过渡期BLOB，OSS迁移完成后可清空';

CALL `_ca_add_col_if_missing`(
  'non_standard_sales_cases', 'product_affiliation',
  'ADD COLUMN `product_affiliation` json DEFAULT NULL COMMENT ''产品归属（JSON 数组：{major:产品大类, minor:产品小类}）'' AFTER `industry_prestige`'
);

CALL `_ca_add_col_if_missing`(
  'sales_cases', 'registered_company_name',
  'ADD COLUMN `registered_company_name` varchar(255) DEFAULT NULL AFTER `solution`'
);
CALL `_ca_add_col_if_missing`(
  'sales_cases', 'registered_company_credit_code',
  'ADD COLUMN `registered_company_credit_code` varchar(32) DEFAULT NULL AFTER `registered_company_name`'
);
CALL `_ca_add_col_if_missing`(
  'sales_cases', 'product_affiliation',
  'ADD COLUMN `product_affiliation` json DEFAULT NULL COMMENT ''产品归属（产品小类列表）'' AFTER `industry_prestige`'
);
CALL `_ca_add_col_if_missing`(
  'sales_cases', 'attachment_key',
  'ADD COLUMN `attachment_key` varchar(128) DEFAULT NULL COMMENT ''关联 case_attachments.attachment_key'' AFTER `product_affiliation`'
);

DROP PROCEDURE IF EXISTS `_ca_add_col_if_missing`;

SET FOREIGN_KEY_CHECKS = 1;

-- 增量 DDL 完成。若需补 OSS 路径，继续执行 03_incremental_case_attachments_oss.sql
