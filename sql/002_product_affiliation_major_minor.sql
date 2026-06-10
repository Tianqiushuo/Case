-- product_affiliation 结构升级：JSON 数组元素为 {"major":"产品大类","minor":"产品小类"}
-- 列类型保持 JSON，由 backfill_product_affiliation.py 按新型号映射表重写数据

ALTER TABLE sales_cases
    MODIFY COLUMN product_affiliation JSON NULL
    COMMENT '产品归属（JSON 数组：{major:产品大类, minor:产品小类}）';

ALTER TABLE non_standard_sales_cases
    MODIFY COLUMN product_affiliation JSON NULL
    COMMENT '产品归属（JSON 数组：{major:产品大类, minor:产品小类}）';
