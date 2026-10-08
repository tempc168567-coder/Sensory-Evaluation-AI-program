from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = Field(default="local", description="local | dev | staging | prod")
    app_version: str = Field(default="0.1.0")

    database_url: str = Field(
        default="postgresql+asyncpg://sensory:sensory@db:5432/sensory",
        description="async SQLAlchemy DSN",
    )
    database_pool_size: int = 10
    database_max_overflow: int = 20

    redis_url: str = Field(default="redis://redis:6379/0")

    jwt_secret: str = Field(default="dev-secret-change-me")
    jwt_algorithm: str = "HS256"
    jwt_access_ttl_seconds: int = 3600
    jwt_refresh_ttl_seconds: int = 60 * 60 * 24 * 14

    session_token_ttl_seconds: int = 60 * 60 * 2

    log_level: str = "INFO"
    log_format: str = Field(default="json", description="json | console")

    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])

    # Email / SMTP
    smtp_host: str = Field(default="mailhog")
    smtp_port: int = Field(default=1025)
    smtp_user: str = Field(default="")
    smtp_password: str = Field(default="")
    smtp_from: str = Field(default="noreply@sensory.local")
    smtp_tls: bool = Field(default=False)

    # MinIO / S3 object storage (empty endpoint = disabled, use local filesystem)
    minio_endpoint: str = Field(default="", description="host:port, e.g. minio:9000")
    minio_access_key: str = Field(default="minioadmin")
    minio_secret_key: str = Field(default="minioadmin")
    minio_bucket: str = Field(default="sensory-exports")
    minio_presigned_ttl_hours: int = Field(default=24)

    # Runner public URL (used in invitation emails)
    runner_base_url: str = Field(default="http://localhost/run")

    # Base URL for the admin frontend (used in user invitation emails)
    app_base_url: str = Field(default="http://localhost")


@lru_cache
def get_settings() -> Settings:
    return Settings()
