"""Central configuration.

pydantic-settings reads values from environment variables and from the .env file,
validates their types, and gives us one typed `settings` object to import anywhere.
"""
from functools import lru_cache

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
    rerank_candidates: int = 30   # how many embedding results the reranker re-scores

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

    # Uploads
    upload_dir: str = "data/raw/uploads"
    max_upload_mb: int = 50

    # Leave empty to use Postgres; tests set e.g. "sqlite:///test.db"
    database_url_override: str = ""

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
