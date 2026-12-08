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
    # Optimizations queued or running at once before POST /optimize answers 429. None means no limit; the public
    # Render demo sets it so that nobody can fill the single worker's queue.
    max_active_runs: int | None = Field(default=None, ge=1)

    # Fuel prices of Mataró (the depot, where the trucks refuel): the official REST service of the Ministry for
    # the Ecological Transition (Geoportal de Gasolineras), read at most every fuel_refresh_minutes.
    # The service moved from sedeaplicaciones.minetur.gob.es (answering 503 since December 2026) to
    # energia.serviciosmin.gob.es; the old address is still tried if the new one fails.
    fuel_prices_url: str = "https://energia.serviciosmin.gob.es/ServiciosRESTCarburantes/PreciosCarburantes"
    fuel_prices_fallback_url: str | None = (
        "https://sedeaplicaciones.minetur.gob.es/ServiciosRESTCarburantes/PreciosCarburantes"
    )
    fuel_province_id: str = "08"  # Barcelona
    fuel_municipality: str = "Mataró"
    fuel_municipality_id: str | None = None  # looked up by name in the province when not set
    fuel_refresh_minutes: int = 15
    # Used only until the first successful reading (then the last reading is kept): diesel (Gasóleo A), EUR/L.
    fuel_reference_diesel_eur_l: float = 1.45

    # Trusted deployment configuration, never supplied by an API caller.
    osrm_host: str = "127.0.0.1"
    osrm_max_locations: int = Field(default=25, ge=2, le=300)
    osrm_timeout_s: float = Field(default=10, gt=0, le=30)
    osrm_max_response_bytes: int = Field(default=262144, ge=1024, le=4194304)
    osrm_port: int = Field(default=5000, ge=1, le=65535)
    osrm_snap_limit_m: float = Field(default=100.0, gt=0, allow_inf_nan=False)
    osrm_bounds: tuple[float, float, float, float] = (1.90, 41.30, 3.00, 42.15)

    @property
    def database_configured(self) -> bool:
        return bool(self.database_url or self.db_host.strip())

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
