-- ============================================================
-- case_archiving Navicat 部署脚本 (1/2) DDL
-- 说明：DROP 后重建全部表（存在则覆盖）
-- 用法：Navicat 连接服务器 -> 查询 -> 打开/粘贴 -> 运行
-- ============================================================

CREATE DATABASE IF NOT EXISTS `case_archiving`
  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE `case_archiving`;

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;
SET UNIQUE_CHECKS = 0;
SET SQL_MODE = 'NO_AUTO_VALUE_ON_ZERO';

DROP TABLE IF EXISTS `ingest_files`;
CREATE TABLE `ingest_files` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `file_path` varchar(512) NOT NULL,
  `file_name` varchar(255) NOT NULL,
  `sha256` varchar(64) NOT NULL,
  `format` varchar(16) NOT NULL,
  `region` varchar(32) DEFAULT NULL,
  `status` varchar(32) NOT NULL,
  `created_at` datetime NOT NULL DEFAULT (now()),
  `updated_at` datetime NOT NULL DEFAULT (now()),
  PRIMARY KEY (`id`),
  UNIQUE KEY `sha256` (`sha256`)
) ENGINE=InnoDB AUTO_INCREMENT=196 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
DROP TABLE IF EXISTS `prestige_taxonomy`;
CREATE TABLE `prestige_taxonomy` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `tag_code` varchar(64) NOT NULL,
  `domain_l1` varchar(32) NOT NULL,
  `label_l2` varchar(128) NOT NULL,
  `description` varchar(255) DEFAULT NULL,
  `version` varchar(16) NOT NULL DEFAULT 'v1',
  `sort_order` int NOT NULL DEFAULT '0',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_tag_code_version` (`tag_code`,`version`)
) ENGINE=InnoDB AUTO_INCREMENT=70 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
DROP TABLE IF EXISTS `case_segments`;
CREATE TABLE `case_segments` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `ingest_file_id` bigint NOT NULL,
  `segment_index` int NOT NULL,
  `page_start` int DEFAULT NULL,
  `page_end` int DEFAULT NULL,
  `customer_guess` varchar(255) DEFAULT NULL,
  `audit_status` varchar(32) NOT NULL,
  `discard_reason` varchar(255) DEFAULT NULL,
  `audit_json` json DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT (now()),
  PRIMARY KEY (`id`),
  KEY `ingest_file_id` (`ingest_file_id`),
  CONSTRAINT `case_segments_ibfk_1` FOREIGN KEY (`ingest_file_id`) REFERENCES `ingest_files` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=1201 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
DROP TABLE IF EXISTS `case_attachments`;
CREATE TABLE `case_attachments` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `attachment_key` varchar(128) NOT NULL COMMENT '全局唯一键，如 att:华北:003',
  `mime_type` varchar(64) NOT NULL DEFAULT 'application/pdf',
  `file_data` longblob COMMENT '过渡期BLOB',
  `file_size` bigint NOT NULL COMMENT '字节数',
  `sha256` char(64) NOT NULL COMMENT '内容哈希',
  `oss_path` varchar(512) DEFAULT NULL COMMENT 'OSS完整URL',
  `storage_path` varchar(256) DEFAULT NULL COMMENT 'bucket/key',
  `source_type` varchar(32) NOT NULL COMMENT 'mineru_sliced | doc_converted',
  `page_start` int DEFAULT NULL COMMENT '源 PDF 起始页（1-based）',
  `page_end` int DEFAULT NULL COMMENT '源 PDF 结束页（1-based）',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_attachment_key` (`attachment_key`),
  KEY `idx_sha256` (`sha256`)
) ENGINE=InnoDB AUTO_INCREMENT=1185 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
DROP TABLE IF EXISTS `sales_cases`;
CREATE TABLE `sales_cases` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `segment_id` bigint DEFAULT NULL,
  `case_key` varchar(128) NOT NULL,
  `case_index` int DEFAULT NULL,
  `customer_name` varchar(255) NOT NULL,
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
  `registered_company_name` varchar(255) DEFAULT NULL,
  `registered_company_credit_code` varchar(32) DEFAULT NULL,
  `source_collection` varchar(255) DEFAULT NULL,
  `project_time` varchar(64) DEFAULT NULL,
  `total_amount` decimal(18,2) DEFAULT NULL,
  `device_count` int DEFAULT NULL,
  `industry_prestige` varchar(512) DEFAULT NULL,
  `product_affiliation` json DEFAULT NULL COMMENT '产品归属（产品小类列表）',
  `attachment_key` varchar(128) DEFAULT NULL COMMENT '关联 case_attachments.attachment_key',
  `raw_json` json NOT NULL,
  `review_flag` int NOT NULL,
  `created_at` datetime NOT NULL DEFAULT (now()),
  `updated_at` datetime NOT NULL DEFAULT (now()),
  PRIMARY KEY (`id`),
  UNIQUE KEY `case_key` (`case_key`),
  KEY `segment_id` (`segment_id`),
  KEY `fk_sales_cases_attachment_key` (`attachment_key`),
  CONSTRAINT `fk_sales_cases_attachment_key` FOREIGN KEY (`attachment_key`) REFERENCES `case_attachments` (`attachment_key`),
  CONSTRAINT `sales_cases_ibfk_1` FOREIGN KEY (`segment_id`) REFERENCES `case_segments` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=1453 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
DROP TABLE IF EXISTS `case_field_provenance`;
CREATE TABLE `case_field_provenance` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `sales_case_id` bigint NOT NULL,
  `field_name` varchar(64) NOT NULL,
  `source` varchar(32) NOT NULL,
  `value_snapshot` text,
  `created_at` datetime NOT NULL DEFAULT (now()),
  PRIMARY KEY (`id`),
  KEY `sales_case_id` (`sales_case_id`),
  CONSTRAINT `case_field_provenance_ibfk_1` FOREIGN KEY (`sales_case_id`) REFERENCES `sales_cases` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=968418 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
DROP TABLE IF EXISTS `case_prestige_tags`;
CREATE TABLE `case_prestige_tags` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `sales_case_id` bigint NOT NULL,
  `taxonomy_id` bigint NOT NULL,
  `map_source` varchar(32) NOT NULL DEFAULT 'manual',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_case_taxonomy` (`sales_case_id`,`taxonomy_id`),
  KEY `taxonomy_id` (`taxonomy_id`),
  CONSTRAINT `case_prestige_tags_ibfk_1` FOREIGN KEY (`sales_case_id`) REFERENCES `sales_cases` (`id`),
  CONSTRAINT `case_prestige_tags_ibfk_2` FOREIGN KEY (`taxonomy_id`) REFERENCES `prestige_taxonomy` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=3063 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
DROP TABLE IF EXISTS `non_standard_sales_cases`;
CREATE TABLE `non_standard_sales_cases` (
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
) ENGINE=InnoDB AUTO_INCREMENT=394 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

SET FOREIGN_KEY_CHECKS = 1;
SET UNIQUE_CHECKS = 1;

-- DDL 完成。请继续执行 02_dml.sql
