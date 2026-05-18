"""Application configuration via environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql://postgres:postgres@localhost:55432/acmetech_rag"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    embedding_model: str = "BAAI/bge-small-en-v1.5"
    cross_encoder_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    data_dir: str = "data"
    policies_path: str = "data/policies/access_policies.json"

    vector_candidate_k: int = 12
    fts_candidate_k: int = 12
    final_top_k: int = 6


@lru_cache
def get_settings() -> Settings:
    return Settings()
