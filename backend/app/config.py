from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "AudioCoach AI"
    debug: bool = False

    # Database
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/audiocoach"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # JWT
    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24  # 24 hours

    # File storage (S3-compatible — works with Cloudflare R2)
    storage_backend: str = "local"  # "local" | "s3"
    upload_dir: str = "uploads"
    s3_endpoint_url: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket: str = "audiocoach-uploads"
    s3_region: str = "auto"
    max_file_size_mb: int = 200

    # Celery
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    # Credits
    free_analyses_per_day: int = 1
    signup_bonus_credits: int = 5

    # CORS
    cors_origins: str = "http://localhost:5173,http://localhost:5174,http://localhost:3000"
    cors_origin_regex: str = r"^https://.*\.vercel\.app$"

    # AI Assessment LLM Integration (server-side only, with automatic failover)
    llm_enabled: bool = True
    llm_provider_order: str = "gemini,groq"
    llm_timeout_seconds: float = 20.0
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"

    # Email & Auth Verification / Password Reset
    email_backend: str = "console"  # "console" | "resend" | "smtp"
    email_from: str = "Musique <no-reply@musique.app>"
    email_reply_to: str = ""
    resend_api_key: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True
    frontend_url: str = "http://localhost:5173"
    email_verification_expire_hours: int = 24
    password_reset_expire_minutes: int = 30
    auth_email_cooldown_seconds: int = 60
    auth_email_ip_limit: int = 10
    auth_email_ip_window_seconds: int = 900
    require_email_verification: bool = False

    @property
    def effective_frontend_url(self) -> str:
        return (self.frontend_url or "http://localhost:5173").rstrip("/")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def llm_providers(self) -> list[str]:
        return [p.strip().lower() for p in self.llm_provider_order.split(",") if p.strip()]

    @property
    def is_s3_storage(self) -> bool:
        return self.storage_backend.lower() == "s3" or bool(self.s3_access_key and self.s3_secret_key)

    def _normalize_redis_url(self, url: str) -> str:
        if not url:
            return url
        # Upstash Redis only supports database 0
        if "upstash.io" in url or url.startswith("rediss://"):
            from urllib.parse import urlparse, urlunparse
            parsed = urlparse(url)
            return urlunparse((parsed.scheme, parsed.netloc, "/0", parsed.params, parsed.query, parsed.fragment))
        return url

    @property
    def effective_celery_broker_url(self) -> str:
        url = self.celery_broker_url
        if not url or url in ("redis://localhost:6379/1", "redis://redis:6379/1"):
            if self.redis_url and self.redis_url not in ("redis://localhost:6379/0", "redis://redis:6379/0"):
                url = self.redis_url
        return self._normalize_redis_url(url or self.redis_url)

    @property
    def effective_celery_result_backend(self) -> str:
        url = self.celery_result_backend
        if not url or url in ("redis://localhost:6379/2", "redis://redis:6379/2"):
            if self.redis_url and self.redis_url not in ("redis://localhost:6379/0", "redis://redis:6379/0"):
                url = self.redis_url
        return self._normalize_redis_url(url or self.redis_url)

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
