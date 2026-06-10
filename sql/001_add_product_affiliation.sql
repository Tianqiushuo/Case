-- 产品归属：入库时根据型号映射表写入，查询/筛选直接读此字段（JSON 数组，元素为产品小类）
ALTER TABLE sales_cases
    ADD COLUMN product_affiliation JSON NULL COMMENT '产品归属（产品小类列表）' AFTER industry_prestige;

ALTER TABLE non_standard_sales_cases
    ADD COLUMN product_affiliation JSON NULL COMMENT '产品归属（产品小类列表）' AFTER industry_prestige;
