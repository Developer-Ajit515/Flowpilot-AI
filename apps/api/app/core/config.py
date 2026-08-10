"""Application configuration loaded from environment variables.

All secrets and deployment-specific values come from the environment
(see .env.example at the repository root). Nothing here is hardcoded
for production use.
"""
from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Application ---
    app_name: str = "FlowPilot AI"
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    frontend_origin: str = "http://localhost:3000"

    # --- Database ---
    database_url: str = Field(
        default="postgresql+psycopg://flowpilot:flowpilot@localhost:5432/flowpilot",
        description="SQLAlchemy database URL. Postgres+pgvector in production.",
    )

    # --- Redis / queue ---
    redis_url: str = "redis://localhost:6379/0"
    task_queue_mode: Literal["celery", "eager"] = "eager"

    # --- Auth ---
    jwt_secret: str = Field(default="dev-only-secret-change-me", description="HS256 signing secret")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 14

    # --- AI provider (OpenAI-compatible) ---
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_provider: Literal["openai_compatible", "disabled", "test"] = "openai_compatible"
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536
    # USD per 1M tokens, used for cost estimation in ai_usage. Override per deployment.
    llm_input_cost_per_mtok: float = 0.15
    llm_output_cost_per_mtok: float = 0.60
    embedding_cost_per_mtok: float = 0.02

    # --- Storage ---
    storage_backend: Literal["local", "s3"] = "local"
    storage_local_path: str = "./storage"
    s3_endpoint: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket: str = "flowpilot-documents"
    max_upload_bytes: int = 25 * 1024 * 1024  # 25 MB

    # --- Rate limiting ---
    rate_limit_enabled: bool = True
    rate_limit_requests: int = 120
    rate_limit_window_seconds: int = 60
    auth_rate_limit_requests: int = 10
    auth_rate_limit_window_seconds: int = 60

    # --- ML ---
    ml_model_dir: str = "./ml_models"

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
