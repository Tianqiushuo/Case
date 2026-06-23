# filebase + 案例助手 K8s 流水线集成

## 分工（尽量少动外部）

| 组件 | 谁发布 | 做什么 |
|------|--------|--------|
| **dw-case-api / dw-case-web** | 案例助手 **K8s 流水线** | `kubectl apply -k deploy/k8s/overlays/production` 或 `case-assistant-production.yaml` |
| **基座 Flask** | filebase 既有发布 | 已有 `cases_proxy`，**默认**转发到集群内 `dw-case-api`（无需改 nginx） |
| **前端 /case/** | filebase 静态构建 | 继续请求同源 `/sf/api/cases/...` |

## 请求链路

```text
浏览器  GET /sf/api/cases/auth/config
  ↓ filebase APISIX（已有 /sf/ → Flask，不用改）
Flask   GET /api/cases/auth/config     ← dw_api/app/flask_mount.py
  ↓ HTTP（集群内 DNS）
K8s     dw-case-api:8000/api/cases/...  ← 案例流水线部署，API_ROUTE_PREFIX=/api
```

`/sf-webproxy/api/*` 是 ATrust VPN 脚本，与案例 API **无关**；案例路径固定 `/sf/api/cases/*`。

## 案例流水线（你要做的）

```bash
# 构建镜像（流水线通常已配置）
docker build -f deploy/Dockerfile -t itharbor.sangfor.com/sundray/dw-case-api:<tag> .
# web 同理

# 部署
kubectl apply -k deploy/k8s/overlays/production
```

验收（集群内）：

```bash
curl -s http://dw-case-api.case-assistant.svc.cluster.local:8000/api/health/db
```

## 基座侧（一般不用动）

`config.py` 与 **`.env.pro.example`** 默认：

```text
DW_CASE_API_BASE=http://dw-case-api.case-assistant.svc.cluster.local:8000
```

- Flask 与案例 **同集群**：默认即可，**不必**再加环境变量
- Flask 在集群外：仅设 `DW_CASE_API_BASE` 为可达的案例 API 地址（一条 env，不用改网关）

**不必**重发基座镜像也能先试：在现有 Flask 部署加一条  
`DW_CASE_API_BASE=http://dw-case-api.case-assistant.svc.cluster.local:8000`  
（当前 502 是因为旧默认 `127.0.0.1:8001` 或正式 `.env` 未含该变量）

## 前端

无需改路径；`VITE_CASE_API_SAME_ORIGIN=true`，仍走 `/sf/api/cases/...`。

## 本地开发

Vite 直连 `127.0.0.1:8001`（`VITE_CASE_API_PROXY`），不经过 Flask/K8s。
