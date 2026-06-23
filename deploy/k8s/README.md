# 客户案例助手 K8s 部署

## 环境对照

| 环境 | 数据库 | 配置方式 |
|------|--------|----------|
| **本地开发** | `127.0.0.1` / `root` / 本机 MySQL | 复制 `deploy/env/local.env.example` → `dw_api/.env` |
| **K8s 生产** | `10.6.100.31` / `sdkb` / `case_archiving` | ConfigMap + Secret（见下方） |

## 本地开发

```powershell
cd D:\Codes\xr_base_api\dw_api
copy deploy\env\local.env.example .env
# 按需修改 MYSQL_PASSWORD
python -m uvicorn app.main:app --host 0.0.0.0 --port 8002 --reload
```

前端 `dw_web` 使用 Vite 代理到 `8002`，无需额外配置。

## K8s 部署（生产）

### 方式一：单文件

```bash
# 修改 case-assistant-production.yaml 中的镜像 tag、Ingress host、CORS_ORIGINS
kubectl apply -f deploy/k8s/case-assistant-production.yaml
```

### 方式二：Kustomize 分层

```bash
# 生产 overlay（含服务器库 ConfigMap + Secret）
kubectl apply -k deploy/k8s/overlays/production
```

`overlays/production/secret-api.yaml` 含数据库密码，**勿提交到公开 Git**；可用：

```bash
kubectl create secret generic dw-case-api-secret \
  --namespace case-assistant \
  --from-literal=MYSQL_PASSWORD='xID1189eiCwrwV' \
  --dry-run=client -o yaml > deploy/k8s/overlays/production/secret-api.yaml
```

## 镜像构建（示例）

```bash
# API
cd dw_api
docker build -t itharbor.sangfor.com/sundray/dw-case-api:latest -f deploy/Dockerfile .

# Web（需先 npm run build）
cd dw_web
npm run build
docker build -t itharbor.sangfor.com/sundray/dw-case-web:latest -f deploy/Dockerfile .
```

## 健康检查

- API: `GET /api/health`、`GET /api/health/db`
- 页面: `GET /case/`
