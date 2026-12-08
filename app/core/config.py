"""Central configuration.

pydantic-settings reads values from environment variables and from the .env file,
validates their types, and gives us one typed `settings` object to import anywhere.
"""
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Isnad"
    environment: str = "dev"
    warmup_models: bool = True   # load the embedding model when the server starts

    postgres_user: str = "isnad"
    postgres_password: str = "isnad_dev_password"
    postgres_db: str = "isnad"
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    qdrant_url: str = "http://localhost:6333"
    redis_url: str = "redis://localhost:6379/0"

    # Retrieval
    use_reranker: bool = True

    # Observability (Langfuse). Leave the keys empty to switch tracing off.
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_base_url: str = "https://cloud.langfuse.com"

    # Security
    injection_mode: str = "hybrid"   # rules | classifier | hybrid
    rerank_candidates: int = 50   # how many embedding results the reranker re-scores

    # LLM (Gemini). The key lives ONLY in .env — never in code, never on GitHub.
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    # Tried in order if the main model is overloaded (503) or rate-limited (429)
    gemini_fallback_models: str = "gemini-3.5-flash,gemini-2.5-flash-lite"

    @property
    def gemini_models(self) -> list[str]:
        """Main model first, then the fallbacks (no duplicates)."""
        models = [self.gemini_model] + [m.strip() for m in self.gemini_fallback_models.split(",")]
        return list(dict.fromkeys(m for m in models if m))

    # Auth (JWT). CHANGE jwt_secret in .env for anything beyond local development!
    jwt_secret: str = "dev-only-secret-change-me-in-env-0123456789"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 8   # one working day

    # Uploads
    upload_dir: str = "data/raw/uploads"
    max_upload_mb: int = 50

    # --- web UI (Step 19) ---
    cors_origins: list[str] = ["http://localhost:3000"]   # the Next.js dev server

    # Leave empty to use Postgres; tests set e.g. "sqlite:///test.db"
    database_url_override: str = ""

    @field_validator("jwt_secret")
    @classmethod
    def _secret_long_enough(cls, value: str) -> str:
        if len(value) < 32:   # an empty or short secret would let anyone forge tokens
            raise ValueError("JWT_SECRET must be at least 32 characters.")
        return value

    @property
    def database_url(self) -> str:
        if self.database_url_override:
            return self.database_url_override
        return (f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
                f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}")

    @property
    def postgres_dsn(self) -> str:
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    """Create the settings once and reuse them (cached)."""
    return Settings()
