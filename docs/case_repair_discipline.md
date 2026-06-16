# 案例数据修复纪律（固化）

> 每次修复必须：**根因 → 数据库写库 → 全库扫描同类 → 沉淀脚本/规则**。

## 五条硬性约束

1. **禁止「掩饰性」修复** — 不得修改前端/API 映射以隐藏错误字段，使页面「看上去没错」；错误必须在 DB 与 plan 源数据中纠正。
2. **禁止「弥补性」修复** — 不得发现一个错案只修这一条。必须走完：**探索根因 → 完成修复 → 沉淀经验（脚本/规则/文档）→ 全库扫描同类 → 批量修复**。
3. **禁止 AI 捏造** — 不得编造客户名、数据、段落或「合理推测」的正文；无源依据不得写库。
4. **禁止总结性表述** — 入库正文须使用 MinerU/PPT **原文**，不得改写为概括句、营销总结或自行归纳的要点（除非源文档本身即为要点列表）。
5. **不逞强** — 不确认的数据（字段归属、客户对应、页码、是否应清空等）必须先核实再继续；必要时向业务方或用户提供源文件对照后请求协助。

## 字段映射 SOP

| UI 展示 | PDF 段落 | DB 字段 |
|---------|----------|---------|
| 客户简介 | 用户背景 / 用户简介 / 项目背景 | `project_scene` + `project_background`（API 映射） |
| 客户需求 | 需求分析 / 客户需求 / 建设需求 | `requirements` |
| 方案介绍 | 解决方案 / 方案设计 / **建设内容** | `solution` |
| 方案效果 | 价值收益 / 方案价值 / 功能价值 / 方案亮点 / 客户价值 / **用户证言** | `pain_points` |

能源/区域经典案例版式：**用户简介 → project_scene；建设内容 → solution；功能价值 → pain_points**。

## 附件切片纪律

| 检查项 | 规则 |
|--------|------|
| 页数 | `case_attachments.page_start == page_end` 时，PDF _blob 必须只有 **1 页** |
| 标题校验 | PDF 首页须含 `customer_name` 或 MinerU 标题 hint |
| 尾页串案 | 若 PDF 第 2 页出现**其他客户**标题 → 裁掉尾页并重传 OSS |
| `attachment_key` | 保持 `att:{case_key}`，不随意换页 |
| **独立案例文件** | `inbox/*/商业|教育|制造业/` 下 docx，或**文件名含客户名**的单案文件（非 `A、B` 合集名）→ `page_range=[1,总页数]`，**禁止只切第 1 页** | 

工具：`scripts/fix_attachment_extra_page.py`、`scripts/scan_standalone_attachment_slice.py`、`scripts/fix_standalone_attachment_slice_db.py`

## 正文污染模式（须写库清除）

| 模式 | 示例 | 处理 |
|------|------|------|
| 跨案尾缀 | 需求末出现「政府办公」而客户为**学院** | 截断 `requirements` |
| 方案尾缀 | `**04** **中共天津市委党校**` | 截断 `solution` |
| 需求误入效果 | `pain_points` 含「1. 本地化部署」 | 清空/迁回 `requirements` |
| 简介误入效果 | 医院/教育局/stat 简介在 `pain_points` | `looks_like_background_not_effect` 清空 |
| 建设+价值混排 | `solution` 含「功能价值:」 | 拆分到 `solution` + `pain_points` |
| MinerU 图片污染 | `价值要点5**:png) ![](images/…` | `strip_mineru_image_pollution` + 全库 scan |
| Markdown 符号污染 | `**>**`、不成对 `**`、PPT 标签串 `**定位攻击源账号** **阻断威胁**` | `strip_mineru_markdown_artifacts` + `fix_markdown_artifacts_db.py` |
| **拼图页多案混排** | `project_scene` 含「集安市中医院」「吉林市儿童医院」等多家标题 | `strip_collage_pollution_from_fields` + `fix_case_quality_db.py` |
| **标准三段式 PPT** | 项目背景/需求分析/方案设计 错位或方案效果串目录页 | `ipsip_case_sections` + `fix_heilongjiang_section_mapping.py` |
| 用户证言误入方案 | `solution` 含「**用户证言**」 | 拆至 `pain_points` |
| 拓扑 OCR | 方案拓扑设备标签串 | `_cut_solution_pollution_tail` |

## 标准修复流程

```bash
cd dw_api

# 1. 扫描
python scripts/scan_case_quality_issues.py          # 项目过程/缺页/简介≈方案/拼图污染
python scripts/scan_solution_effect_mismatch.py
python scripts/scan_attachment_extra_pages.py   # 附件多页串案

# 2. 修复（先 dry-run）
python scripts/fix_case_quality_db.py             # 拼图拆字段 + 项目过程截断
python scripts/fix_heilongjiang_section_mapping.py  # 项目背景/需求分析/方案设计
python scripts/fix_attachment_missing_pages.py    # docx 单案缺页补传 OSS
python scripts/fix_target_cases_manual.py
python scripts/fix_effect_image_pollution.py   # 价值要点/png/images 污染 + 用户证言
python scripts/fix_markdown_artifacts_db.py --scan
python scripts/fix_markdown_artifacts_db.py    # **>** / 不成对 ** 全库修复

# 3. 重启 API（必须，否则仍读旧进程缓存）
powershell -ExecutionPolicy Bypass -File scripts/restart_dev.ps1

# 4. JSON ↔ DB 双写校验（每次修复后必做）
python scripts/compare_json_db_cases.py --case-keys 江西:005   # 单案漂移
python scripts/compare_json_db_cases.py --regions 江西 河南 --sync-json-from-db  # DB→JSON metadata 对齐
python scripts/sync_plan_json_to_db.py --from-drift-report output/json_db_drift/report.json  # 将 JSON 同步落库

# 5. 列字段 vs raw_json 漂移（写库脚本若末尾覆盖 stale raw，会导致 API 读到污染正文）
python scripts/scan_raw_json_column_drift.py
python scripts/fix_raw_json_column_sync_db.py          # 以列字段为准同步 raw_json
python scripts/scan_standalone_attachment_slice.py   # 独立案例文件被错误单页切片
python scripts/fix_standalone_attachment_slice_db.py   # 整份重切并写 plan page_range
```

报告目录：`output/case_quality_scan/`、`output/solution_effect_scan/`、`output/attachment_scan/`、`output/json_db_drift/`

## JSON ↔ DB 双写纪律（2026-06-16 起强制）

> **禁止**仅在 plan JSON 或仅在内存中修复而不落库；API/UI 读的是 MySQL `sales_cases`。

| 步骤 | 工具 | 说明 |
|------|------|------|
| 1. 写库 + 同步 JSON | `scripts/case_fix_sync.apply_case_fix` | 所有 `fix_*_db.py` 应调用此函数，或等价双写后 `verify_json_db_match` |
| 2. 漂移扫描 | `scripts/compare_json_db_cases.py` | 对比 `CONTENT_FIELDS`（正文 + 客户名 + 附件键等） |
| 3. JSON→DB 补同步 | `scripts/sync_plan_json_to_db.py` | 批量 persist；或 `--full-region-persist` 调 `persist_cases_to_db.py` |
| 3b. **漂移以展示为准** | `scripts/sync_drift_from_api_display.py` | 漂移报告 → `GET /sf/api/cases/{id}` → 双写 DB+JSON |
| 4. DB 去重 | `scripts/scan_db_same_region_name_duplicates.py` | JSON 去重后必须再扫 DB 孤儿/同名重复 |

**`fix_*_db.py` 模板**：

```python
from case_fix_sync import apply_case_fix

with SessionLocal() as db:
    apply_case_fix(db, CASE_KEY, FIX_FIELDS, source=SOURCE, via_map=VIA_MAP)
    db.commit()
```

**`batch_fix_case_quality.py`（dw_plan）**：JSON 去重/合并后必须 `--persist` 或手动 `sync_plan_json_to_db.py --regions …`，否则 DB 仍保留旧行。


## 东北等区域「拼图页」附件说明（图二类）

| 现象 | 根因 | 是否切片 bug |
|------|------|--------------|
| 附件 PDF 一页内 2×2/4 宫格多医院 | 源 PPT 为**案例拼图页**（如 `黑吉辽医疗案例【医疗】.pptx`、`吉林省案例集【折页】.pptx`） | **否**，一页即设计如此 |
| `project_scene` 与 `solution` 完全相同且串多家医院 | MinerU 按页 OCR，**整页线性读出**四家标题+亮点，写入同一字段 | **正文入库问题** |
| `plan page_range [4,4]` 但 pdf_cache 合集有 40 页 | 合集 PDF 页数 ≠ 单案附件页数；**不能**用合集 pdf_cache 对比判断缺页 | 误判 |

**切片逻辑**：每案 `page_range: [N,N]` → 附件为合集第 N 页整页 PDF（含拼图全部象限）。

**正文修复**：`extract_collage_customer_block` 按医院标题截断 → `split_collage_block_to_fields` 拆为简介（项目主题）+ 方案（亮点句）。

**扫描**：`python scripts/scan_case_quality_issues.py` → `collage_pollution` / `scene_solution_dup`。

## 附件 PDF「版式乱码」说明

单独案例附件来自 **PPT/DOC 原样切页**（`attachment_slicer.slice_pdf` → PyMuPDF `insert_pdf`），**不做页内重排或 OCR**。

| 现象 | 根因 | 是否切片 bug |
|------|------|--------------|
| 标题意外换行（如「天津海事」/「局」分两行） | PPT 文本框固定宽度，导出 PDF 时按框内排版硬换行 | **否**，源版式即如此 |
| 多栏/色块内文字顺序错乱 | MinerU OCR 按视觉块读取，与 DOM 顺序不一致 | 正文入库问题，非附件 PDF |
| `**项目背景**` 混入方案介绍 | MinerU markdown 段标题未在 ingest 时剥离 | 正文入库问题 |

**结论**：附件 PDF 的「乱码/换行」多数是 **源 PPT 设计 + PDF 导出** 所致；DB 字段污染需走 MinerU 段切分（`ipsip_case_sections` / `mineru_value`）修复，不能靠前端掩盖。

## 相关文档

- `docs/solution_effect_mismatch.md` — 方案效果/价值收益
- `docs/solution_field_mismatch.md` — 方案介绍污染
- `docs/attachment_customer_mismatch.md` — 客户名与 PDF 标题
