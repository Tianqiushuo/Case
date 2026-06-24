# 正式环境 502 排障 — filebase 案例 API

## 现象

- `GET /sf/api/cases/auth/config` → **502** `application/json`
- `/sf/api/tags`、`/sf/api/records` 仍 **200**（基座 Flask 正常）
- aTrust 域无 Cookie 时 curl 会 **302/307 登录**，需在浏览器已登录后看 Network，或测 `filebase.sundray.com`

## 已确认根因（2026-06-24 抓包）

Response body：

```json
{
  "detail": "案例 API 不可用: [Errno -2] Name or service not known",
  "dw_case_api_base": "http://dw-case-api.case-assistant.svc.cluster.local:8000"
}
```

| 项 | 结论 |
|----|------|
| Flask 是否弃用？ | **否**，tags 200 证明 Flask 在跑 |
| `cases_proxy` 是否挂载？ | **是**，否则 404 而非带 JSON 的 502 |
| 真正问题 | filebase Flask **在 K8s 集群外**，无法解析 `*.svc.cluster.local` |

`dw-case-api.case-assistant.svc.cluster.local` **仅集群内 Pod** 可解析；filebase Flask 跑在集群外 VM/容器时，该地址必然 DNS 失败。

## 修复（运维工单）

### 步骤 1：确认 dw-case-api 已部署（集群内）

```bash
kubectl -n case-assistant get pods -l app=dw-case-api
curl -s http://dw-case-api.case-assistant.svc.cluster.local:8000/api/health/db
# 期望：database=connected, mysql_host=10.6.100.31
```

若 Pod 未就绪：跑 `xr_base_api` 流水线，apply `deploy/k8s/filebase-api-only.yaml`。

### 步骤 2：为集群外 Flask 配置可达的 DW_CASE_API_BASE

**不要**在集群外 Flask 使用 `cluster.local`。改为 Flask 所在网络能访问的地址，例如：

```bash
# 任选一种（由运维提供实际值）
DW_CASE_API_BASE=http://<K8s节点内网IP>:<NodePort>
# 或
DW_CASE_API_BASE=http://<dw-case-api Ingress 内网域名或 IP>
```

获取 NodePort 示例：

```bash
kubectl -n case-assistant get svc dw-case-api
# 若无 NodePort，可临时：kubectl expose ... --type=NodePort
```

修改 **filebase Flask 流水线环境变量** 或正式 `.env` 后 **滚动重启 Flask**。

### 步骤 3：验收

```bash
# 无 SSO（filebase.sundray.com）
curl -s "https://filebase.sundray.com/sf/api/cases/auth/config"
# 期望：{"required":true,"login_url":"..."}

# aTrust 域：浏览器登录后 F12 → /sf/api/cases/auth/config → 200
```

自检（Flask 发版含 6bea803+）：

```bash
curl -s "https://filebase.sundray.com/sf/api/health/cases-proxy"
# 期望：cases_proxy=mounted, dw_case_api_base=运维配置的外网/内网地址（非 cluster.local）
```

## 502 类型对照

| Response `detail` | 含义 | 处理 |
|-------------------|------|------|
| `Name or service not known` + `cluster.local` | Flask 在集群外用了 K8s 内网 DNS | 改 `DW_CASE_API_BASE` 为集群外可达地址 |
| `Connection refused` + `127.0.0.1:8001` | 未配 env，连本机旧端口 | 配 `DW_CASE_API_BASE` |
| 404 HTML | 未注册 `cases_proxy` | 重发 xr_base_api Flask 流水线 |
| 200 | 正常 | — |

## 架构说明（Flask 未弃用）

```text
浏览器 /sf/api/cases/*
  → APISIX → Flask cases_proxy（必须）
  → DW_CASE_API_BASE → dw-case-api FastAPI
  → MySQL 10.6.100.31
```

仅当 Flask **与 dw-case-api 同集群** 时，才可用：

```bash
DW_CASE_API_BASE=http://dw-case-api.case-assistant.svc.cluster.local:8000
```

## 无需修改

- filebase APISIX / nginx **不用**新增 `/sf/api/cases` 规则
- 前端路径保持 `/sf/api/cases/...`

## 相关文档

- [PIPELINE-RELEASE.md](./PIPELINE-RELEASE.md)
- [DEPLOY-FILEBASE.md](./DEPLOY-FILEBASE.md)
