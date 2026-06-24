# 流水线发布说明（案例助手 + filebase 集成）

本项目 **由 GitLab 流水线构建/部署**，开发侧 **无需** 本地 `docker build` 或 `kubectl apply`。

## 仓库与分支

| 仓库 | 分支 | 流水线产物 |
|------|------|------------|
| `xr_base_api` | `develop_uat` | **dw-case-api** 镜像 + K8s 滚动更新；**filebase Flask** 基座镜像 |
| `xr_base_web` | `develop_uat` | 基座前端 `dist/`（含 `/case/` 案例页） |

## 开发侧（每次发版）

1. 合并/推送到 `develop_uat`（已完成则跳过）
2. 在 GitLab 打开对应 Pipeline，等待 **build → deploy** 成功
3. **数据修复**（DML / OSS）不走流水线，Navicat 执行 `sql/export/patches/*.sql` 即可

## 流水线自动携带的配置（已在仓库固化，勿手改集群）

### dw-case-api（K8s ConfigMap）

- `APP_ENV=production`
- `MYSQL_HOST=10.6.100.31` / `MYSQL_USER=sdkb` / `MYSQL_DATABASE=case_archiving`
- `API_ROUTE_PREFIX=/api`
- `CORS_ORIGINS` 含 `filebase-sundray.atrust.sangfor.com`

清单：`deploy/k8s/filebase-api-only.yaml` 或 `case-assistant-production.yaml`  
密码：`MYSQL_PASSWORD` 由流水线 Secret / 变量注入，**不在 Git 明文**

### filebase Flask 基座

`.env.pro.example` 已兜底：

```bash
DW_CASE_API_BASE=http://dw-case-api.case-assistant.svc.cluster.local:8000
```

流水线发布 Flask 时应以 `.env.pro.example` 为模板；若流水线用 CI 变量覆盖，变量名同上。

## 运维一次性核对（流水线变量 / K8s Secret）

| 项 | 期望值 | 说明 |
|----|--------|------|
| `MYSQL_PASSWORD` | 生产库密码 | K8s Secret `dw-case-api-secret` |
| `DW_CASE_API_BASE` | `http://dw-case-api.case-assistant.svc.cluster.local:8000` | filebase Flask 环境 |
| 镜像仓库 | `itharbor.sangfor.com/sundray/dw-case-api` | 流水线 tag 由 CI 生成 |

## 发布后验收

```bash
# 1) 集群内（运维 Pod exec 或跳板机）
curl -s http://dw-case-api.case-assistant.svc.cluster.local:8000/api/health/db
# 期望：database=connected, mysql_host=10.6.100.31

# 2) 外网 filebase 全链路
curl -s "https://filebase-sundray.atrust.sangfor.com/sf/api/cases/auth/config"
# 期望：{"required":true,"login_url":"..."}  非 502

# 3) 案例页（基座前端流水线产物）
# 浏览器打开 /case/ ，搜索、翻页、附件预览
```

502 排障见 [OPS-TICKET-502.md](./OPS-TICKET-502.md)（多为 Flask 未加载 `DW_CASE_API_BASE` 或 dw-case-api 未就绪）。

## 请求链路（不变）

```text
浏览器 /sf/api/cases/*
  → filebase APISIX /sf/ → Flask cases_proxy
  → dw-case-api.case-assistant:8000/api/cases/*
  → MySQL 10.6.100.31 / case_archiving
```
