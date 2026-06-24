# 正式环境 502 排障 — filebase 案例 API

## 推荐架构（无需改运维 env）

filebase 基座 **`cases_proxy` 进程内 ASGI**（默认）：

```text
浏览器 /sf/api/cases/*
  → APISIX strip /sf
  → Flask /api/cases/*  （cases_proxy 蓝图）
  → 同进程 dw_api FastAPI
  → MySQL case_archiving @ 10.6.100.31
```

**不需要** `DW_CASE_API_BASE`，**不需要** K8s `cluster.local` DNS。

发版：推送 `xr_base_api` → `develop_uat` 流水线重建 Flask 镜像即可。

### 验收

```bash
curl -s "https://filebase.sundray.com/sf/api/health/cases-proxy"
# 期望：{"mode":"embedded","cases_proxy":"mounted"}

curl -s "https://filebase.sundray.com/sf/api/cases/auth/config"
# 期望：{"required":true,...}
```

aTrust 域需在浏览器登录后看 Network（无 Cookie 会 302 SSO）。

---

## 历史 502：`Name or service not known`

曾配置 `DW_CASE_API_BASE=http://dw-case-api....cluster.local:8000`，Flask 在集群外无法解析。

**现默认已改回进程内模式**；即使 `.env` 里仍留有 `DW_CASE_API_BASE`，只要 **未设** `DW_CASE_USE_REMOTE=1` 就走 embedded。

---

## 可选：独立 K8s dw-case-api + HTTP 转发

仅当需要 API 与 Flask 分进程扩缩容时：

```bash
DW_CASE_USE_REMOTE=1
DW_CASE_API_BASE=http://<Flask可达的 dw-case-api 地址>
```

集群内 Flask 可用 `http://dw-case-api.case-assistant.svc.cluster.local:8000`。

---

## 502 对照

| 现象 | 处理 |
|------|------|
| `mode:embedded` + 500 | 查 Flask 日志；确认 `dw_api/deploy/env/production.env` 中 case_archiving 库可达 |
| `mode:remote` + `Name or service not known` | 取消 `DW_CASE_USE_REMOTE` 或改可达地址 |
| 404 HTML | Flask 镜像过旧，无 cases_proxy |
| aTrust curl 302 | 未登录，非 API 故障 |

## 相关文档

- [DEPLOY-FILEBASE.md](./DEPLOY-FILEBASE.md)
- [PIPELINE-RELEASE.md](./PIPELINE-RELEASE.md)
