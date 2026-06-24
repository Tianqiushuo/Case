# 正式环境 502 排障 — filebase 案例 API

## 现象

- `GET /sf/api/cases/auth/config` → **502**
- `/sf/api/tags`、`/sf/api/records` 仍 **200**（基座 Flask 正常）

## 根因

Flask 已加载 `cases_proxy`，但 **`DW_CASE_API_BASE` 未指向集群内 dw-case-api**（旧默认 `127.0.0.1:8001` → Connection refused）。

## 流水线场景下的修复（推荐）

项目为 **GitLab 流水线发布**，按下面顺序排查，**无需手工 docker/kubectl**（除非流水线未跑通）。

### 1. 确认 dw-case-api 流水线已成功

- 仓库：`xr_base_api`，分支：`develop_uat`
- Pipeline 中 **dw-case-api deploy** 阶段为绿色
- 集群内验收（运维跳板 / Pod exec）：

```bash
curl -s http://dw-case-api.case-assistant.svc.cluster.local:8000/api/health/db
# 期望：database=connected, mysql_host=10.6.100.31
```

若失败：查 Pipeline 日志、K8s Pod 状态、`MYSQL_PASSWORD` Secret。

### 2. 确认 filebase Flask 流水线携带 env

**先区分 502 类型**（避免误判为「未挂载」）：

```bash
# A) cases_proxy 已挂载 → 200，看 dw_case_api_base
curl -s "https://filebase-sundray.atrust.sangfor.com/sf/api/health/cases-proxy"

# B) 上游 dw-case-api 是否可达（Flask 转发后）
curl -s "https://filebase-sundray.atrust.sangfor.com/sf/api/cases/auth/config"
```

| A 结果 | B 结果 | 含义 |
|--------|--------|------|
| 200 + `cases_proxy: mounted` | 502 | **挂载正常**，`DW_CASE_API_BASE` 指向的上游不可达 → 查 dw-case-api 流水线/Pod |
| 404 | — | Flask 镜像过旧，**未含 cases_proxy** → 重发 xr_base_api 流水线 |
| 200 | 200 | 正常 |

流水线变量或 `.env` 模板需含（**已写入 `.env.pro.example`**）：

```bash
DW_CASE_API_BASE=http://dw-case-api.case-assistant.svc.cluster.local:8000
```

重新触发 **filebase Flask** 流水线 deploy（或滚动重启），再验：

```bash
curl -s "https://filebase-sundray.atrust.sangfor.com/sf/api/cases/auth/config"
# 期望：{"required":true,"login_url":"..."}
```

### 3. 手工兜底（仅流水线故障时）

```bash
kubectl apply -f deploy/k8s/filebase-api-only.yaml   # 需 Secret 中 MYSQL_PASSWORD
# Flask 容器加 env DW_CASE_API_BASE=... 后重启
```

## 无需修改

- filebase APISIX / nginx **不用**新增 `/sf/api/cases` 规则
- 前端路径保持 `/sf/api/cases/...`

## 相关文档

- [PIPELINE-RELEASE.md](./PIPELINE-RELEASE.md) — 流水线发版与验收
- [DEPLOY-FILEBASE.md](./DEPLOY-FILEBASE.md) — 集成架构
