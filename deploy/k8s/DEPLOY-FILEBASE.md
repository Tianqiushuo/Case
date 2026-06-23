# filebase 集成（最简方案）

## 基座路由约定

与 `tags`、`files`、`records` 相同：

```text
浏览器   GET /sf/api/cases/auth/config
APISIX   strip /sf
Flask    GET /api/cases/auth/config   ← Blueprint url_prefix="/api/cases"
```

基座所有蓝图统一 `url_prefix="/api/..."`，**不加 `/sf`**（由网关去掉）。

## 案例项目接入方式（当前）

实现文件：`dw_api/app/flask_mount.py`

- 在 **Flask 进程内** 用 ASGI 直调 dw_api FastAPI
- **不需要** 独立 dw-case-api 服务
- **不需要** `DW_CASE_API_BASE` 环境变量
- **不需要** 改 filebase nginx / APISIX

基座仅保留 `api/cases_proxy.py` 一行导入（已存在）。

## 正式环境发布

**只需重新构建并发布基座 Flask 镜像**（`xr_base_api` Dockerfile 已合并 dw_api 依赖）：

```bash
docker build -t <flask-image>:<tag> .
# 滚动重启 filebase 基座 Flask
```

验收：

```bash
curl -s "https://filebase-sundray.atrust.sangfor.com/sf/api/cases/auth/config"
```

## 环境变量

Flask 容器需能读到案例库配置（`dw_api/deploy/env/production.env` 或同名环境变量）：

- `APP_ENV=production`
- `MYSQL_HOST=10.6.100.31`
- `MYSQL_USER=sdkb`
- `MYSQL_DATABASE=case_archiving`
- `MYSQL_PASSWORD`（Secret 注入）

与中间件库可共存，案例 API 使用独立 `case_archiving` 库。

## 本地开发

- 父项目 `npm run dev`（5175）：`/sf/api/cases` 直连 dw_api:8001（Vite 代理）
- 独立 `dw_web`（5173）：同上
- 调试完整 Flask 链路：`python app.py` 后访问 `http://127.0.0.1:5000/api/cases/auth/config`
