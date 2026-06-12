# case_archiving Navicat 部署 SQL

## 文件

| 文件 | 说明 |
|------|------|
| `01_ddl.sql` | 建库 + DROP TABLE + CREATE TABLE（覆盖已有表结构） |
| `02_dml.sql` | 全量 INSERT 数据（约 19MB） |

## Navicat 操作步骤

1. 通过堡垒机 SSH 隧道连接 MySQL（10.6.100.31:3306）
2. **先运行** `01_ddl.sql`（会删除并重建所有表，数据清空）
3. **再运行** `02_dml.sql`（导入全量数据）
4. 验证：

```sql
SELECT 'ingest_files' t, COUNT(*) c FROM ingest_files
UNION ALL SELECT 'sales_cases', COUNT(*) FROM sales_cases
UNION ALL SELECT 'case_attachments', COUNT(*) FROM case_attachments;
```

## 注意

- `case_attachments.file_data` 为空，附件 PDF 通过 `oss_path` 从 OSS 读取
- 服务器需能访问 OSS（itminio.atrust.sangfor.com）
- 若 `02_dml.sql` 过大，可在 Navicat 中调高 max_allowed_packet 或分批执行 `case_archiving_dml_2026-06-12/` 下各 `data_*.sql`
