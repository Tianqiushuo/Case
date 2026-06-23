# 正式环境 502 排障 — filebase 案例 API

## 现象

- `GET /sf/api/cases/auth/config` → **502**，`content-type: application/json`
- `/sf/api/tags`、`/sf/api/records` 仍 **200**（基座 Flask 正常）

## 根因（已确认）

网关 `/sf/` → Flask 正常；Flask 已加载 `cases_proxy`，但 **`DW_CASE_API_BASE` 未指向可访问的 dw-case-api**。

容器内默认 `http://127.0.0.1:8001` → Connection refused → 502。

```text
浏览器 /sf/api/cases/*
  → APISIX /sf/ → Flask /api/cases/*     ✅ cases_proxy 已生效
  → DW_CASE_API_BASE (127.0.0.1:8001)    ❌ dw_api 未部署或未配置
  → 502
```

**不是**前端问题，**不是** nginx 新增 location；需完成 **dw-case-api 部署 + Flask 环境变量**。

---

## 运维工单（两步，同批执行）

### 步骤 1：部署 dw-case-api

```bash
# 构建镜像（仓库 xr_base_api/dw_api）
docker build -t itharbor.sangfor.com/sundray/dw-case-api:<日期tag> -f deploy/Dockerfile .

# 应用清单（仅需 API，无需 Ingress）
kubectl apply -f deploy/k8s/filebase-api-only.yaml
# 修改：镜像 tag、Secret 中 MYSQL_PASSWORD

# 集群内验收
curl -s http://dw-case-api.case-assistant.svc.cluster.local:8000/api/health/db
# 期望 JSON：database=connected, mysql_host=10.6.100.31
```

### 步骤 2：配置 Flask 基座环境变量并滚动重启

在 **filebase 基座 Flask**（xr_base_api）部署中确保已加载（**已写入 `.env.pro.example` 兜底**）：

```bash
DW_CASE_API_BASE=http://dw-case-api.case-assistant.svc.cluster.local:8000
```

`config.py` 默认值同为上述 K8s Service DNS；若线上 `.env` 未覆盖且未部署新版 `config.py`，仍可能落到旧默认 `127.0.0.1:8001` → 502，故运维发布时以 `.env.pro.example` 为准复制到正式 `.env`。

若 Flask 与 dw-api 同机裸部署：

```bash
DW_CASE_API_BASE=http://127.0.0.1:8000
```

重启 Flask 后验收：

```bash
curl -s "https://filebase-sundray.atrust.sangfor.com/sf/api/cases/auth/config"
# 期望：{"required":true,"login_url":"..."}
```

---

## 域名说明

| 域名 | 说明 |
|------|------|
| `filebase-sundray.atrust.sangfor.com` | 当前 SSO 登录域；`.env.production` 构建目标 |
| `filebase.sundray.com` | 若也承载 `/case`，需同一套 Flask + DW_CASE_API_BASE |

---

## 无需修改

- filebase APISIX / nginx **不用**新增 `/sf/api/cases` 规则
- 前端路径保持 `/sf/api/cases/...`
