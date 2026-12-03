"""Backend settings, read from the environment and from the .env file at the repository root."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    db_host: str = "localhost"
    mssql_port: int = 1433
    db_name: str = "BDIADelivery"
    db_user: str = "sa"
    mssql_sa_password: str = Field(default="", repr=False)
    db_odbc_driver: str = "ODBC Driver 18 for SQL Server"
    # A complete SQLAlchemy URL overrides the fields above (CI, another server).
    database_url: str | None = Field(default=None, repr=False)
    cors_origins: str = "http://localhost:5173,http://localhost:5174"

    @property
    def sqlalchemy_url(self) -> str:
        """SQL Server through pyodbc. TrustServerCertificate accepts the container's self-signed certificate."""
        if self.database_url:
            return self.database_url
        odbc = (
            f"DRIVER={{{self.db_odbc_driver}}};SERVER={self.db_host},{self.mssql_port};DATABASE={self.db_name};"
            f"UID={self.db_user};PWD={self.mssql_sa_password};Encrypt=yes;TrustServerCertificate=yes"
        )
        return f"mssql+pyodbc:///?odbc_connect={quote_plus(odbc)}"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
