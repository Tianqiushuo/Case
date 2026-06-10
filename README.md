# 案例查询 API

对接本地 MySQL 数据库 `case_archiving`，为 `dw_web` 案例搜索页提供数据。

## 启动

```bash
cd d:\Codes\dw_api
pip install -r requirements.txt
copy .env.example .env   # 填写 MYSQL_PASSWORD
python -m uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
```

- 文档：http://127.0.0.1:8001/docs
- 健康检查：http://127.0.0.1:8001/api/health/db

## 接口清单

| 方法 | 路径 | 用途 | 前端使用位置 |
|------|------|------|-------------|
| GET | `/api/health` | 服务存活 | 运维 |
| GET | `/api/health/db` | 数据库连通 + 案例计数 | 运维 |
| POST | `/api/cases/search` | 案例搜索/筛选/排序/分页 | 结果列表、筛选面板 |
| GET | `/api/cases/{id}` | 案例详情 | 详情抽屉、PDF 分享 |
| GET | `/api/taxonomy/filters` | 省市区/行业/产品筛选项 | 筛选面板 |

## ID 规则

- **标准案例**：`id = sales_cases.id`
- **非标准案例**：`id = 1000000 + non_standard_sales_cases.id`

## 数据源

- 标准案例：`sales_cases`（当前约 998 条）
- 非标准案例：`non_standard_sales_cases`（当前约 269 条）

字段映射见 `app/services/case_mapper.py`。

## 产品归属（product_affiliation）

产品筛选不再在 API 层做型号映射，改为读取库字段 `product_affiliation`（JSON 数组，元素为产品小类）。

首次升级或本地库需执行：

```bash
python scripts/migrate_product_affiliation.py
python scripts/backfill_product_affiliation.py
```

映射表（入库 pipeline / 回填脚本使用）：

- `data/switch_product_mapping.xlsx` — 交换机
- `data/wireless_product_mapping.xlsx` — 无线

## 环境变量

见 `.env.example`。本地测试默认连接：

```
MYSQL_HOST=127.0.0.1
MYSQL_DATABASE=case_archiving
MYSQL_USER=root
MYSQL_PASSWORD=****
API_PORT=8001
```
