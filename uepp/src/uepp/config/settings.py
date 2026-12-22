from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

CONFIG_DIR = Path(__file__).parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="UEPP_", env_file=".env", extra="ignore")

    database_url: str = "postgresql://postgres:postgres@localhost:5432/uepp"
    paradedb_url: str = "postgresql://postgres:postgres@localhost:5433/uepp"
    db_pool_size: int = 5

    supabase_url: str | None = None
    supabase_jwt_secret: str | None = None      # legacy HS256 projects
    supabase_jwks_url: str | None = None        # asymmetric signing keys
    supabase_service_key: str | None = None
    supabase_jwt_issuer: str | None = None      # default: <supabase_url>/auth/v1
    jwt_audience: str = "authenticated"
    auth_disabled: bool = False                 # LOCAL DEV ONLY: skips the token check, every request is dev_tenant
    dev_tenant: str = "trial"
    public_uploader_role: str = "uepp_admin"    # app_metadata.role allowed to publish public documents

    storage_backend: Literal["local", "supabase"] = "local"
    storage_dir: Path = Path("var/storage")
    storage_bucket: str = "documents"
    max_upload_mb: int = 200

    auto_ingest: bool = True                    # start ingestion as soon as a document is added
    embedding_model: str | None = None          # open item: "provider:model", or "hash-dev" for local work only
    log_file: Path | None = Path("var/logs/uepp.log")   # empty: terminal only
    trace_mask: bool = True                     # hide trace inputs/outputs until UEPP confirms policy
    config_dir: Path = CONFIG_DIR

    @field_validator("log_file", mode="before")
    @classmethod
    def _no_log_file_when_empty(cls, value):
        return None if isinstance(value, str) and not value.strip() else value


class AppConfig:
    """YAML configuration (model tiers, budgets, document conventions)."""

    def __init__(self, directory: Path = CONFIG_DIR):
        def load(name: str) -> dict:
            return yaml.safe_load((directory / name).read_text())

        self.models = load("models.yaml")
        self.budgets = load("budgets.yaml")
        self.ingestion = load("ingestion.yaml")


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def get_config() -> AppConfig:
    return AppConfig(get_settings().config_dir)
