# 案例 PDF → 内网 OSS 上传方案

> 对齐脚本 `oss_upload.py`（itgw MinIO 网关）

## 1. 接口协议

| 项 | 值 |
|----|-----|
| 上传 URL | `POST http://itgw.sangfor.com/platform/minio/oss/upload` |
| Bucket | `sundray-portal` |
| 默认目录 | `agent/case_pdf/{YYYYMMDD}/` |
| 文件名 | 6 位随机字母数字 + `.pdf` |
| 响应 | JSON `{ "url": "http://itminio.sangfor.com/..." }` |

### 表单字段

```
file         → multipart 文件体
bucketName   → sundray-portal
folderName   → agent/case_pdf/20260610/
fileName     → a3Kx9m.pdf
```

## 2. URL 双域名

| 用途 | 域名 |
|------|------|
| 接口返回（内网） | `itminio.sangfor.com` |
| 落库 / 浏览器（atrust） | `https://itminio.atrust.sangfor.com` |

- **落库** `case_attachments.oss_path` → 存 **公网 atrust URL**
- **dw_api 服务端拉取** → 自动换回内网 `itminio.sangfor.com`

实现：`app/services/oss_client.py` 中 `to_public_url` / `to_internal_url`

## 3. 数据流

```mermaid
flowchart LR
  subgraph ingest [入库 dw_plan / 迁移脚本]
    BLOB[(file_data BLOB)] --> UP[upload_pdf_bytes]
    UP --> GW[itgw 上传网关]
    GW --> OSS[(MinIO)]
    UP --> DB[(oss_path 公网URL)]
  end
  subgraph read [读取 dw_api]
    FE[前端查看PDF] --> API[GET /attachment/pdf]
    API --> FETCH[fetch_oss_bytes 内网URL]
    FETCH --> OSS
    API -->|BLOB降级| BLOB
  end
```

## 4. 实施步骤

### Step 1 — DDL（一次性）

```bash
mysql case_archiving < sql/migrate_v6_oss_path.sql
```

新增字段：`oss_path`、`storage_path`；`file_data` 改为可空。

### Step 2 — 配置 `.env`

```env
OSS_UPLOAD_URL=http://itgw.sangfor.com/platform/minio/oss/upload
OSS_BUCKET_NAME=sundray-portal
OSS_FOLDER_PREFIX=agent/case_pdf
OSS_INTERNAL_HOST=itminio.sangfor.com
OSS_PUBLIC_BASE=https://itminio.atrust.sangfor.com
```

### Step 3 — 批量迁移（BLOB → OSS）

```bash
# 试运行
python scripts/backfill_attachments_to_oss.py --dry-run --limit 5

# 正式迁移
python scripts/backfill_attachments_to_oss.py
```

每条附件：读 `file_data` → 上传 → 写 `oss_path` + `storage_path`。

### Step 4 — 验证

1. 随机抽 5 条案例，前端「查看原始资料」可打开 PDF
2. 确认 `oss_path` 为 `https://itminio.atrust.sangfor.com/...`
3. API 日志无 BLOB 降级警告

### Step 5 — 新案例入库（dw_plan 改造，后续）

`AttachmentRepository.upsert_pdf()` 改为：

1. 切片 PDF 字节
2. 调用 `upload_pdf_bytes`（或 HTTP 调 dw_api 上传接口）
3. 只写 `oss_path`，不再写 `file_data`

### Step 6 — BLOB 清理（稳定 30 天后）

```sql
UPDATE case_attachments SET file_data = NULL WHERE oss_path IS NOT NULL;
```

## 5. 风险与注意

| 风险 | 应对 |
|------|------|
| itgw 仅内网可达 | 迁移脚本在办公网/服务器跑，不在纯外网 |
| 上传超时（大 PDF） | timeout=600s，与脚本一致 |
| 公网 URL 浏览器打不开 | 前端仍走 API 代理 `/attachment/pdf`，不直连 OSS |
| 重复迁移 | 脚本跳过已有 `oss_path` 的记录 |

## 6. 代码映射

| oss_upload.py | dw_api |
|---------------|--------|
| `CONFIG.upload_url` | `settings.oss_upload_url` |
| `CONFIG.bucket_name` | `settings.oss_bucket_name` |
| `CONFIG.folder_name` | `settings.oss_folder_prefix` |
| `to_public_url()` | `oss_client.to_public_url()` |
| `random_filename()` | `oss_client.random_filename()` |
| `upload()` | `oss_client.upload_pdf_bytes()` |
