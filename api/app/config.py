"""全局配置：全部经环境变量注入，Key 不落库。"""
import logging
import os
import secrets
from pathlib import Path


def _load_env_file() -> None:
    """加载 api/.env（若存在），不覆盖已存在的环境变量。

    容器部署由 docker compose 的 env_file 注入；此处理服务本地开发，
    免去每次手动 set 环境变量。
    """
    if os.getenv("APP_ENV") == "test":
        return
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


_load_env_file()


def _signing_key():
    value = os.getenv("SECRET_KEY", "").strip()
    if len(value.encode("utf-8")) < 32 or value in {
        "dev-secret-change-me-in-prod", "change-me-to-a-random-string",
    } or len(set(value)) < 10:
        if os.getenv("APP_ENV", "development") == "production":
            raise RuntimeError("生产环境必须设置至少32字节的随机 SECRET_KEY")
        # Never accept a publicly documented key, even in a developer instance.
        # This fallback is process-local; deployments must configure a stable random key.
        logging.getLogger(__name__).warning("签名密钥未安全配置，使用临时随机密钥；服务重启后需重新登录")
        return secrets.token_urlsafe(48)
    return value


def _split_origins(v: str) -> list[str]:
    return [x.strip() for x in v.split(",") if x.strip()]


class Settings:
    APP_ENV: str = os.getenv("APP_ENV", "development")
    APP_NAME: str = "智导·多智能体智能助教子系统"
    API_V1_PREFIX: str = "/api/v1"
    DEMO_LOGIN_ENABLED: bool = os.getenv("DEMO_LOGIN_ENABLED", "false").lower() == "true"
    ACCOUNT_REQUEST_URL: str = os.getenv("ACCOUNT_REQUEST_URL", "").strip()

    SECRET_KEY: str = _signing_key()
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "720"))

    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://zhidao:zhidao@localhost:5432/zhidao",
    )

    DEEPSEEK_API_KEY: str = os.getenv("DEEPSEEK_API_KEY", "")
    DEEPSEEK_BASE_URL: str = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
    DEEPSEEK_MODEL: str = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
    LLM_LOCAL: bool = os.getenv("LLM_LOCAL", "false").lower() == "true"
    SOURCE_ARCHIVE_DIR: str = os.getenv("SOURCE_ARCHIVE_DIR", "dev_data/archives")
    LLM_TIMEOUT: float = float(os.getenv("LLM_TIMEOUT", "60"))
    LLM_TEMPERATURE: float = float(os.getenv("LLM_TEMPERATURE", "0.7"))
    LLM_MAX_TOKENS: int = int(os.getenv("LLM_MAX_TOKENS", "2048"))

    SCHEDULER_ENABLED: bool = os.getenv("SCHEDULER_ENABLED", "true").lower() == "true"
    SNAPSHOT_CRON_HOUR: int = int(os.getenv("SNAPSHOT_CRON_HOUR", "2"))

    HISTORY_WINDOW: int = int(os.getenv("HISTORY_WINDOW", "12"))

    CORS_ORIGINS: list[str] = _split_origins(
        os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:8080,http://localhost")
    )


settings = Settings()


def validate_production() -> None:
    if settings.APP_ENV not in {"development", "test", "production"}:
        raise RuntimeError("APP_ENV 必须为 development、test 或 production")
    if settings.APP_ENV != "production":
        return
    if settings.DEMO_LOGIN_ENABLED:
        raise RuntimeError("生产环境禁止启用隔离内测登录")
    from sqlalchemy.engine import make_url
    url = make_url(settings.DATABASE_URL)
    if url.get_backend_name() != "postgresql" or not url.password or (
        len(url.password) < 16 or url.password.startswith("change-me") or len(set(url.password)) < 8
    ):
        raise RuntimeError("生产环境必须使用 PostgreSQL 并配置随机数据库密码")
    if not settings.CORS_ORIGINS or any(
        not origin.startswith("https://") or "*" in origin for origin in settings.CORS_ORIGINS
    ):
        raise RuntimeError("生产环境 CORS_ORIGINS 必须显式设置为 HTTPS 站点")
    if not settings.LLM_LOCAL and (
        not settings.DEEPSEEK_API_KEY or "xxxxxxxx" in settings.DEEPSEEK_API_KEY
    ):
        raise RuntimeError("生产环境必须配置有效模型密钥或显式启用本地模型")


validate_production()
