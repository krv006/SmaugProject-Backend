from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_SECRET_KEY = "change-me-dev-secret-key-min-32-chars!!"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Umumiy
    PROJECT_NAME: str = "SmaugProject"
    VERSION: str = "0.1.0"
    ENV: Literal["dev", "staging", "production", "test"] = "dev"
    API_PREFIX: str = "/api/v1"
    LOG_LEVEL: str = "INFO"

    # Metadata bazasi (PostgreSQL)
    DATABASE_URL: str = "postgresql+psycopg://smaug:smaug@localhost:5432/smaug"
    DB_ECHO: bool = False

    # Redis (navbat, kesh, rate-limit). Bo'sh bo'lsa, rate-limit xotirada ishlaydi.
    REDIS_URL: str | None = None

    # Sirlar
    SECRET_KEY: str = Field(default=_DEV_SECRET_KEY, min_length=32)
    # AES-256-GCM kaliti: base64 (32 bayt). `python -m app.core.crypto` bilan generatsiya qilinadi.
    ENCRYPTION_KEY: str | None = None

    # Tokenlar
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    COOKIE_SECURE: bool = True
    # Frontend boshqa saytda (masalan, *.vercel.app) bo'lsa "none": aks holda brauzer cookie'ni yubormaydi
    COOKIE_SAMESITE: Literal["strict", "lax", "none"] = "strict"

    # Login himoyasi
    LOGIN_MAX_ATTEMPTS: int = 5
    LOGIN_BLOCK_MINUTES: int = 15
    PASSWORD_MIN_LENGTH: int = 10

    # CORS: faqat ilovaning o'z domeni
    CORS_ORIGINS: list[str] = []

    # Fayllar: yuklangan asl fayllar va DuckDB fayllari (Docker'da /srv/storage)
    STORAGE_DIR: str = "storage"
    FILE_MAX_MB: int = Field(default=200, ge=1)

    # Ma'lumot manbalari
    DATASOURCE_CONNECT_TIMEOUT: int = Field(default=10, ge=1, le=60)
    SYNC_INTERVAL_MINUTES: int = Field(default=60, ge=5)
    SCAN_INTERVAL_HOURS: int = Field(default=24, ge=1)

    # So'rovlar
    TIMEZONE: str = "Asia/Tashkent"  # "bu oy", "oxirgi N kun" shu vaqt bo'yicha
    QUERY_CACHE_TTL: int = Field(default=600, ge=0)  # soniya, 0: keshlanmaydi
    DUCKDB_MEMORY_LIMIT: str = "1GB"  # bitta so'rov uchun
    DUCKDB_THREADS: int = Field(default=4, ge=1)

    @property
    def is_production(self) -> bool:
        return self.ENV == "production"

    @model_validator(mode="after")
    def _check_production_secrets(self) -> "Settings":
        if self.COOKIE_SAMESITE == "none" and not self.COOKIE_SECURE:
            raise ValueError("COOKIE_SAMESITE=none faqat COOKIE_SECURE=true bilan ishlaydi")
        if self.is_production:
            if self.SECRET_KEY == _DEV_SECRET_KEY:
                raise ValueError("Production'da SECRET_KEY almashtirilishi shart")
            if not self.COOKIE_SECURE:
                raise ValueError("Production'da COOKIE_SECURE=true bo'lishi shart")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
