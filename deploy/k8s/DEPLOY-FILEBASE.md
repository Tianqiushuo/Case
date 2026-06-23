# filebase 集成部署说明（不改 filebase nginx）

## 推荐方案：仅部署 dw-case-api

filebase 网关**已有** `/sf/` → Flask（去掉 `/sf` 前缀）。案例 API 由 Flask `cases_proxy` 转发到 dw_api。

```text
浏览器  GET /sf/api/cases/search
   ↓ filebase 网关（已有，无需改）
Flask   GET /api/cases/search          ← cases_proxy.py
   ↓ DW_CASE_API_BASE
dw_api  GET /api/cases/search          ← API_ROUTE_PREFIX=/api
```

### 运维工单 A：案例 API（本仓库 K8s）

```bash
# 1. 构建并推送镜像（含 API_ROUTE_PREFIX=/api 代码）
cd dw_api
docker build -t itharbor.sangfor.com/sundray/dw-case-api:<tag> -f deploy/Dockerfile .

# 2. 修改 filebase-api-only.yaml 中镜像 tag、Secret 密码后 apply
kubectl apply -f deploy/k8s/filebase-api-only.yaml

# 3. 集群内验收（在任意 Pod 或跳板机）
curl -s http://dw-case-api.case-assistant.svc.cluster.local:8000/api/health/db
```

**不要**为 filebase 单独加 `/sf/api` Ingress 直连 `dw-case-api`（会 404：FastAPI 只认 `/api/*`）。

### 运维工单 B：基座 Flask（xr_base_api，与 A 同批或紧随其后）

Flask 镜像需包含 `api/cases_proxy.py`，并增加环境变量：

```bash
DW_CASE_API_BASE=http://dw-case-api.case-assistant.svc.cluster.local:8000
# 若 Flask 与 dw-api 同节点本机：http://127.0.0.1:8000
```

验收（filebase 域名或 Flask 入口）：

```bash
curl -s https://filebase-sundray.atrust.sangfor.com/sf/api/cases/auth/config
# 或
curl -s http://<flask>:5000/api/cases/auth/config
```

### 前端

`xr_base_web` 构建已使用 `VITE_CASE_API_SAME_ORIGIN=true`，路径 `/sf/api/cases/...`，**无需**改 filebase nginx。

---

## 独立域名方案（case-assistant.example.com）

使用 `case-assistant-production.yaml` 或 `kubectl apply -k deploy/k8s/overlays/production`。

- Ingress `/sf/api` → **dw-case-web**（Pod 内 nginx 将 `/sf/api/` 改写为 `/api/`）
- **禁止** Ingress `/sf/api` → `dw-case-api` 直连

---

## 部署前本地验收

```powershell
cd D:\Codes\xr_base_api\dw_api
# 重启 dw_api 使 API_ROUTE_PREFIX=/api 生效
python scripts/verify_case_api_route.py --dw-api http://127.0.0.1:8001

# Flask 启动后
python scripts/verify_case_api_route.py `
  --dw-api http://127.0.0.1:8001 `
  --flask http://127.0.0.1:5000
```

全部 PASS 后再申请 K8s 工单。

---

## ConfigMap 必含项

| 变量 | 值 |
|------|-----|
| `APP_ENV` | `production` |
| `API_ROUTE_PREFIX` | `/api` |
| `API_PORT` | `8000` |
| `MYSQL_HOST` | `10.6.100.31` |

readiness：`GET /api/health/db`（非 `/sf/api/health/db`）
