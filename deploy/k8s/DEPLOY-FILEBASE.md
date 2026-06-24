# filebase + 案例助手 — 流水线集成

## 分工

| 组件 | 发布方式 | 说明 |
|------|----------|------|
| **dw-case-api** | `xr_base_api` **GitLab 流水线** | 构建镜像 → K8s `case-assistant` 命名空间 |
| **filebase Flask 基座** | `xr_base_api` **同仓库流水线** | 含 `cases_proxy`，转发至 dw-case-api |
| **前端 /case/** | `xr_base_web` **流水线** | 构建 `dist/`，嵌入基座静态资源 |
| **案例 DML** | **Navicat 手工** | 不走流水线；OSS 共用，本地上传后 SQL 写地址 |

详细步骤见 [PIPELINE-RELEASE.md](./PIPELINE-RELEASE.md)。

## 请求链路

```text
浏览器  GET /sf/api/cases/auth/config
  ↓ filebase APISIX（已有 /sf/ → Flask，不用改）
Flask   GET /api/cases/auth/config     ← dw_api/app/flask_mount.py
  ↓ HTTP（集群内 DNS）
K8s     dw-case-api:8000/api/cases/...  ← 流水线部署，API_ROUTE_PREFIX=/api
  ↓
MySQL   10.6.100.31 / case_archiving    ← 线上生产库
```

## 开发发版（流水线）

```text
git push origin develop_uat   →  GitLab Pipeline 自动 build + deploy
```

**不需要**本地执行 `docker build` / `kubectl apply`（除非流水线故障临时手工兜底）。

## 基座路由（默认，无需 env）

`cases_proxy` **进程内 ASGI** 直调 `dw_api`（同 Flask 镜像、同进程）：

```text
浏览器 /sf/api/cases/* → APISIX → Flask cases_proxy → dw_api FastAPI → case_archiving
```

无需 `DW_CASE_API_BASE`。发版 `xr_base_api` Flask 流水线即可。

可选独立 K8s API：`DW_CASE_USE_REMOTE=1` + `DW_CASE_API_BASE=...`

## 前端

路径不变：`VITE_CASE_API_SAME_ORIGIN=true`，请求同源 `/sf/api/cases/...`。

## 本地开发

Vite 直连 `127.0.0.1:8001`（`VITE_CASE_API_PROXY`），不经过 Flask/K8s。
