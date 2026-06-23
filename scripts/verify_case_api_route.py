#!/usr/bin/env python3
"""部署前/后验收：案例 API 路由是否与基座 /sf/ → Flask → dw_api 一致。

用法：
  # 仅验 dw_api（K8s Pod / 本机）
  python scripts/verify_case_api_route.py --dw-api http://127.0.0.1:8001

  # 验整条 filebase 链路（需 Flask 已配 DW_CASE_API_BASE）
  python scripts/verify_case_api_route.py \\
    --dw-api http://127.0.0.1:8001 \\
    --flask http://127.0.0.1:5000 \\
    --browser-base http://127.0.0.1:5000/sf

退出码 0 = 全部通过；非 0 = 存在阻塞项。
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request


def _get(url: str, timeout: float = 10.0) -> tuple[int, str, dict | None]:
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            try:
                data = json.loads(body) if body.strip() else None
            except json.JSONDecodeError:
                data = None
            return resp.status, body[:500], data
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return exc.code, body[:500], None
    except urllib.error.URLError as exc:
        return -1, str(exc.reason), None


def _check(name: str, url: str, expect_status: int = 200, json_key: str | None = None) -> bool:
    status, body, data = _get(url)
    ok = status == expect_status
    detail = f"status={status}"
    if json_key and data and isinstance(data, dict):
        ok = ok and json_key in data
        detail += f", {json_key}={data.get(json_key)!r}"
    elif not ok and body.strip().startswith("<"):
        detail += " (HTML 响应，多为网关未 strip /sf 或 Flask 未注册 cases_proxy)"
    print(f"{'PASS' if ok else 'FAIL'}  {name}")
    print(f"       {url}")
    print(f"       {detail}")
    if not ok and body:
        print(f"       body: {body[:200]}")
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description="案例 API 路由验收")
    parser.add_argument("--dw-api", required=True, help="dw_api 根地址，如 http://127.0.0.1:8001")
    parser.add_argument("--flask", default="", help="Flask 基座根地址，如 http://127.0.0.1:5000")
    parser.add_argument(
        "--browser-base",
        default="",
        help="浏览器同源前缀，默认 {flask}/sf；用于模拟 /sf/api/cases",
    )
    args = parser.parse_args()

    dw = args.dw_api.rstrip("/")
    flask = args.flask.rstrip("/") if args.flask else ""
    browser = (args.browser_base or f"{flask}/sf").rstrip("/") if flask else ""

    results: list[bool] = []

    print("=== dw_api 直连（K8s readiness 同源）===")
    results.append(_check("dw_api health", f"{dw}/api/health", json_key="status"))
    results.append(_check("dw_api health/db", f"{dw}/api/health/db", json_key="database"))
    results.append(
        _check("dw_api auth/config", f"{dw}/api/cases/auth/config", json_key="required")
    )

    # 旧前缀应失败，防止误用未重启的进程
    old_status, _, old_data = _get(f"{dw}/sf/api/health")
    old_ok = old_status == 404
    print(f"{'PASS' if old_ok else 'FAIL'}  dw_api 旧前缀 /sf/api 应 404（确认已用 API_ROUTE_PREFIX=/api）")
    print(f"       {dw}/sf/api/health -> status={old_status}")
    results.append(old_ok)

    if flask:
        print("\n=== Flask cases_proxy（filebase 集成关键）===")
        results.append(
            _check("Flask proxy auth/config", f"{flask}/api/cases/auth/config", json_key="required")
        )
        results.append(_check("Flask proxy health/db", f"{flask}/api/health/db", json_key="database"))

    if browser:
        print("\n=== 浏览器路径 /sf/api/cases（经 Flask strip /sf）===")
        results.append(
            _check(
                "browser auth/config",
                f"{browser}/api/cases/auth/config",
                json_key="required",
            )
        )

    print("\n=== 汇总 ===")
    passed = sum(results)
    total = len(results)
    print(f"{passed}/{total} 通过")
    if passed < total:
        print("\n常见原因：")
        print("  - dw_api 未重启，仍监听 /sf/api → 重启并确认 API_ROUTE_PREFIX=/api")
        print("  - Flask 未部署 cases_proxy 或未设 DW_CASE_API_BASE → 502/404")
        print("  - K8s Ingress 将 /sf/api 直连 dw-case-api（应走 dw-case-web nginx 或 filebase Flask）")
        return 1
    print("验收通过，可提交运维工单。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
