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

    # File storage ("local" | "r2" | "s3")
    storage_backend: str = "local"
    upload_dir: str = "uploads"

    # Cloudflare R2 (S3-compatible object storage — preferred)
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket_name: str = "musique-audio"
    r2_endpoint_url: str = ""

    # Legacy S3-compatible aliases (backward compatibility)
    s3_endpoint_url: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket: str = ""
    s3_region: str = "auto"
    max_file_size_mb: int = 200

    # Celery / Cloud Run Jobs Task Execution
    # "auto" preserves Celery/BackgroundTasks locally & in V1; set "cloud_run_job" on Cloud Run
    task_runner: str = "auto"  # "auto" | "cloud_run_job" | "celery" | "background"
    gcp_project_id: str = ""
    gcp_region: str = "us-central1"
    cloud_run_job_name: str = ""
    cloud_run_job_container_name: str = ""
    cloud_run_job_timeout_seconds: int = 600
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

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def llm_providers(self) -> list[str]:
        return [p.strip().lower() for p in self.llm_provider_order.split(",") if p.strip()]

    @property
    def is_object_storage(self) -> bool:
        return self.storage_backend.strip().lower() in ("r2", "s3")

    @property
    def is_s3_storage(self) -> bool:
        return self.is_object_storage

    @property
    def effective_storage_access_key(self) -> str:
        return (self.r2_access_key_id or self.s3_access_key or "").strip()

    @property
    def effective_storage_secret_key(self) -> str:
        return (self.r2_secret_access_key or self.s3_secret_key or "").strip()

    @property
    def effective_storage_bucket(self) -> str:
        if self.storage_backend.strip().lower() == "s3" and self.s3_bucket.strip():
            return self.s3_bucket.strip()
        return (self.r2_bucket_name or self.s3_bucket or "musique-audio").strip()

    @property
    def effective_storage_endpoint_url(self) -> str:
        ep = (self.r2_endpoint_url or self.s3_endpoint_url or "").strip()
        if ep:
            return ep.rstrip("/")
        acct = (self.r2_account_id or "").strip()
        if acct and (self.storage_backend.strip().lower() == "r2" or not self.s3_endpoint_url):
            return f"https://{acct}.r2.cloudflarestorage.com"
        return ""

    @property
    def effective_task_runner(self) -> str:
        runner = (self.task_runner or "auto").strip().lower()
        if runner in ("cloud_run_job", "celery", "background"):
            return runner
        return "auto"

    @property
    def effective_storage_region(self) -> str:
        if self.storage_backend.strip().lower() == "r2" or self.r2_account_id or self.r2_endpoint_url:
            return "auto"
        region = (self.s3_region or "auto").strip()
        if not self.effective_storage_endpoint_url and region == "auto":
            return "us-east-1"
        return region or "auto"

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
