from functools import lru_cache
import os
import tempfile
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore")

    # LLM config (defaults to Gemini 2.5 Flash via LiteLLM)
    llm_model: str = "gemini/gemini-2.5-flash"
    gemini_api_key: str = ""
    openai_api_key: str = ""
    ollama_api_base: str = ""

    # GitHub config
    github_token: str = ""
    github_webhook_secret: str = ""

    # Infrastructure
    redis_url: str = "redis://localhost:6379/0"
    database_url: str = "postgresql://bughunter:bughunter_dev@localhost:5432/bughunter"

    # Sandbox limits
    sandbox_image: str = "python:3.11-slim"
    sandbox_mem_limit: str = "512m"
    sandbox_timeout_seconds: int = 30
    workspace_base_dir: str = os.path.join(tempfile.gettempdir(), "automend_workspaces")


@lru_cache
def get_settings() -> Settings:
    return Settings()
