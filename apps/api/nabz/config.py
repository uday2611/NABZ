from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url

API_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = API_ROOT.parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="NABZ_",
        env_file=REPO_ROOT / ".env",
        extra="ignore",
    )

    database_url: str = "sqlite:///./data/nabz.db"
    ai_provider: Literal["deterministic", "gemini", "ollama"] = "deterministic"
    gemini_api_key: SecretStr | None = None
    gemini_model: str = Field(default="gemini-3.5-flash-lite", pattern=r"^[a-zA-Z0-9._-]+$")
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = Field(
        default="gemma3:4b", pattern=r"^[a-zA-Z0-9._-]+(?::[a-zA-Z0-9._-]+)?$"
    )
    speech_provider: Literal["demo", "sarvam"] = "demo"
    sarvam_api_key: SecretStr | None = None
    provider_timeout_seconds: float = Field(default=20, gt=0, le=30)
    # Host names the API answers to. Add the deployed host, e.g. ["nabz-api.onrender.com"].
    allowed_hosts: list[str] = Field(
        default_factory=lambda: ["localhost", "127.0.0.1", "api", "testserver"]
    )

    @field_validator("allowed_hosts")
    @classmethod
    def keep_local_hosts(cls, value: list[str]) -> list[str]:
        hosts = [host.strip().lower() for host in value if host.strip()]
        if "*" in hosts:
            raise ValueError("List explicit host names; wildcards are not allowed")
        # Local, Docker Compose and test hosts always stay allowed.
        for local in ("localhost", "127.0.0.1", "api", "testserver"):
            if local not in hosts:
                hosts.append(local)
        return hosts

    @field_validator("ollama_url")
    @classmethod
    def local_ollama_only(cls, value: str) -> str:
        url = urlsplit(value)
        if (
            url.scheme != "http"
            or url.hostname not in {"127.0.0.1", "localhost", "::1"}
            or url.username
            or url.password
            or url.query
            or url.fragment
            or url.path not in {"", "/"}
        ):
            raise ValueError("Ollama must use a local HTTP endpoint")
        return value.rstrip("/")

    @field_validator("ollama_model")
    @classmethod
    def local_model_only(cls, value: str) -> str:
        if "cloud" in value.lower():
            raise ValueError("Select an installed local Ollama model")
        return value

    def resolved_database_url(self) -> URL:
        """Resolve relative SQLite paths from the API directory."""
        url = make_url(self.database_url)
        if url.get_backend_name() == "sqlite":
            if url.database and url.database != ":memory:":
                database = Path(url.database)
                if not database.is_absolute():
                    database = API_ROOT / database
                url = url.set(database=str(database.resolve()))
        elif url.drivername != "postgresql+psycopg":
            raise ValueError("Use SQLite or a postgresql+psycopg database URL")
        return url
