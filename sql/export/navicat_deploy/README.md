# case_archiving Navicat 部署 SQL

## 文件

| 文件 | 说明 |
|------|------|
| `01_ddl.sql` | 建库 + DROP TABLE + CREATE TABLE（覆盖已有表结构） |
| `dml/01_*.sql` … `dml/08_*.sql` | **按表拆分**的全量 DML（Navicat 逐文件执行） |
| `02_dml.sql` | 合并版全量 DML（约 19MB，过大时可不用） |
| `02_incremental_ddl.sql` | 增量 DDL（不删表） |
| `03_incremental_case_attachments_oss.sql` | 总部区 OSS 路径增量 UPDATE |

## Navicat 操作步骤

1. 通过堡垒机 SSH 隧道连接 MySQL
2. **先运行** `01_ddl.sql`
3. **按序号运行** `dml/` 目录下 01 → 08 共 8 个文件
4. 验证：

```sql
SELECT 'ingest_files' t, COUNT(*) c FROM ingest_files
UNION ALL SELECT 'sales_cases', COUNT(*) FROM sales_cases
UNION ALL SELECT 'case_attachments', COUNT(*) FROM case_attachments;
```

## 注意

- `04_case_attachments.sql` 不含 `file_data`，PDF 通过 `oss_path` 从 OSS 读取
- 服务器需能访问 OSS（itminio.atrust.sangfor.com）
