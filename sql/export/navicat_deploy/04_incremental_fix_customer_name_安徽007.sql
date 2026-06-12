-- 修复安徽:007 客户名被截断为「股份有限公司」导致前端标题空白
USE `case_archiving`;
SET NAMES utf8mb4;

UPDATE `sales_cases`
SET
  `customer_name` = '阜阳颍淮农村商业银行股份有限公司',
  `updated_at` = NOW()
WHERE `id` = 7
  AND `case_key` = '安徽:007'
  AND `customer_name` IN ('股份有限公司', '阜阳颍淮农村商业银行股份有限公司');
