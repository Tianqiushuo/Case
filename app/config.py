from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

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
    """对外路由前缀，与项目基座 filebase 一致（如 /sf/api/cases/search）。"""
    api_route_prefix: str = "/sf/api"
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
