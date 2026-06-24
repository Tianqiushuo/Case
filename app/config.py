from __future__ import annotations

import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT = Path(__file__).resolve().parents[1]
_VALID_ENVS = frozenset({"development", "production"})


def _resolve_app_env() -> str:
    """APP_ENV 优先取进程环境变量（K8s / 启动脚本），默认 development。"""
    raw = (os.getenv("APP_ENV") or "development").strip().lower()
    return raw if raw in _VALID_ENVS else "development"


def _resolve_env_files() -> tuple[str, ...]:
    """先加载 deploy/env/{APP_ENV}.env 模板，再由 .env 覆盖（.env 不入库）。"""
    app_env = _resolve_app_env()
    paths: list[Path] = []
    profile = _ROOT / "deploy" / "env" / f"{app_env}.env"
    if profile.is_file():
        paths.append(profile)
    dotenv = _ROOT / ".env"
    if dotenv.is_file():
        paths.append(dotenv)
    return tuple(str(path) for path in paths)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_resolve_env_files(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"

    mysql_host: str = "127.0.0.1"
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = ""
    mysql_database: str = "case_archiving"

    remote_mysql_host: str = ""
    remote_mysql_port: int = 3306
    remote_mysql_user: str = ""
    remote_mysql_password: str = ""
    remote_mysql_database: str = "case_archiving"

    ssh_jump_host: str = ""
    ssh_jump_user: str = ""
    ssh_jump_port: int = 22
    ssh_jump_key_path: str = ""
    ssh_jump_password: str = ""

    sync_api_token: str = ""

    api_host: str = "0.0.0.0"
    api_port: int = 8000
    """对内路由前缀，与 Flask 基座 /api/* 一致（浏览器仍走 /sf/api/cases）。"""
    api_route_prefix: str = "/api"
    cors_origins: str = "http://localhost:5173,http://localhost:5174,http://127.0.0.1:5173,http://127.0.0.1:5174"

    non_standard_id_offset: int = 1_000_000

    oss_upload_url: str = "http://itgw.sangfor.com/platform/minio/oss/upload"
    oss_bucket_name: str = "sundray-portal"
    oss_folder_prefix: str = "agent/case_pdf"
    oss_internal_host: str = "itminio.sangfor.com"
    oss_public_base: str = "https://itminio.atrust.sangfor.com"

    case_auth_required: bool = False
    case_auth_aes_key: str = "254860246sundray"
    case_auth_aes_iv: str = "sundray652202501"
    case_auth_token_ttl_seconds: int = 28800
    case_auth_login_url: str = "https://order.atrust.sangfor.com/sd/index.php/api/clue/caseLogin"

    # 智能搜索：OpenAI 兼容对话 API（如 FastGPT 应用 API Key）
    case_ai_api_base: str = "https://fastgptagent.sangfor.com/api"
    case_ai_api_key: str = ""
    case_ai_model: str = ""
    case_ai_chat_path: str = "/v1/chat/completions"
    case_ai_timeout: float = 60.0

    @property
    def case_ai_configured(self) -> bool:
        """CASE_AI_API_KEY 已配置时 /smart-search 走 LLM 填槽，否则回退 oral 规则。"""
        return bool((self.case_ai_api_base or "").strip() and (self.case_ai_api_key or "").strip())

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def database_url(self) -> str:
        return (
            f"mysql+pymysql://{self.mysql_user}:{self.mysql_password}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_database}?charset=utf8mb4"
        )

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


settings = Settings()
