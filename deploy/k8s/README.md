# 客户案例助手 — 部署说明

> **发布方式：GitLab 流水线**（`develop_uat` → build → deploy）。  
> 详见 [PIPELINE-RELEASE.md](./PIPELINE-RELEASE.md)。

## 环境对照

| 环境 | 数据库 | 配置 |
|------|--------|------|
| **本地开发** | `127.0.0.1` / 本机 MySQL | `deploy/env/development.env` → `dw_api/.env` |
| **线上/K8s** | **`10.6.100.31` / `sdkb` / `case_archiving`** | ConfigMap + Secret（流水线注入） |

## 本地开发

```powershell
cd D:\Codes\xr_base_api\dw_api
copy deploy\env\local.env.example .env
python -m uvicorn app.main:app --host 0.0.0.0 --port 8002 --reload
```

## 线上发版（流水线）

1. 推送 `xr_base_api` / `xr_base_web` → `develop_uat`
2. GitLab Pipeline 成功后验收（见 PIPELINE-RELEASE.md）
3. 案例数据补丁：`sql/export/patches/*.sql` → Navicat（不走流水线）

## K8s 清单（流水线引用）

| 文件 | 用途 |
|------|------|
| `filebase-api-only.yaml` | **推荐**：仅 dw-case-api，供 filebase Flask 转发 |
| `case-assistant-production.yaml` | API + Web + Ingress 一体 |
| `overlays/production/` | Kustomize 分层（ConfigMap 含生产库地址） |

## 健康检查

- API: `GET /api/health/db` → `mysql_host=10.6.100.31`
- 外网: `GET /sf/api/cases/auth/config` → 非 502
