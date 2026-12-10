
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: Literal["development", "production"] = "development"

    host: str = "127.0.0.1"

    port: int = Field(default=8000, ge=1, le=65535)

    workspace_root: Path = Path("./workspaces")

    github_token: SecretStr | None = None

    @field_validator("host")
    @classmethod
    def validate_host(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("HOST cannot be empty")

        return value

    @field_validator("workspace_root")
    @classmethod
    def validate_workspace_root(cls, value: Path) -> Path:
        if not str(value).strip():
            raise ValueError("WORKSPACE_ROOT cannot be empty")

        return value.expanduser().resolve()

    @property
    def is_development(self) -> bool:
        return self.app_env == "development"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
