# 附件原生格式迁移（Phase 0 已落地）

## 已执行

### 1. 内容基线固化（863 条）

`scripts/solidify_case_content_baseline.py --apply`

写入 `sales_cases.raw_json`：

- `content_baseline`：四段正文 + 页码 + 附件 key（迁移 QA 基准）
- `attachment_migration.legacy_attachment_key`：当前 PDF 附件（展示兜底）
- `attachment_migration.display_mode`：默认 `legacy`

正文展示读 DB 列，**不随附件换格式而变**。

### 2. 迁移清单

`scripts/inventory_native_attachment_migration.py`

按源文件物理格式分类（inbox / MinerU origin）：

| 分类 | 含义 | 迁移 |
|------|------|------|
| pdf_native | 源即 PDF | **跳过** |
| office_native | docx/pptx | 需原生切片 + MinerU QA |
| unknown | 源未解析 | 人工核对 |

报告：`output/attachment_migration/native_attachment_migration_inventory_*.json`

### 3. 展示兜底

`app/services/attachment_migration.py` + `attachment.py`

- `display_mode=legacy`（默认）→ 继续读 `legacy_attachment_key`（旧 PDF）
- native 切片 MinerU QA ≥ 阈值后 → `display_mode=native`

## 后续（未实现）

- 原生 slice 实现（pptx/docx 按 page/slide）
- MinerU 重传 + 四段相似度 QA
- `mark_native_qa_result()` 写回 raw_json
