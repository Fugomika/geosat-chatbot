"""Konfigurasi dari environment variable (SRS-NFR-02, SRS-NFR-11)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Basis data platform GEOSAT, akun baca-saja pada view bot_*
    GEOSAT_DB_HOST: str = "localhost"
    GEOSAT_DB_PORT: int = 3306
    GEOSAT_DB_USER: str = "chatbot_ro"
    GEOSAT_DB_PASSWORD: str
    GEOSAT_DB_NAME: str = "mygeosat"

    # Penyimpanan milik bot: konteks, log, batas permintaan
    BOT_DB_PATH: str = "data/bot.sqlite3"

    # WhatsApp Cloud API
    WA_TOKEN: str
    WA_PHONE_NUMBER_ID: str
    WA_VERIFY_TOKEN: str
    WA_APP_SECRET: str
    WA_GRAPH_URL: str = "https://graph.facebook.com/v21.0"

    # Kanal uji Telegram; kosong berarti nonaktif.
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_WEBHOOK_SECRET: str = ""

    # Kanal demo WhatsApp lewat WAHA; kosong berarti nonaktif.
    WAHA_URL: str = ""
    WAHA_API_KEY: str = ""
    WAHA_SESSION: str = "default"
    WAHA_WEBHOOK_HMAC_KEY: str = ""

    # LLM utama: Claude Haiku bila key diisi; kosong berarti langsung memakai endpoint di bawah.
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-haiku-5-5"

    # LLM kompatibel OpenAI (Ollama lokal): utama bila tanpa Claude, cadangan bila Claude dipakai.
    LLM_BASE_URL: str = "http://ollama:11434/v1"
    LLM_MODEL: str = "qwen2.5:3b"
    LLM_API_KEY: str = "ollama"
    LLM_FALLBACK_BASE_URL: str = ""
    LLM_FALLBACK_MODEL: str = ""
    LLM_FALLBACK_API_KEY: str = ""

    OPEN_METEO_URL: str = "https://api.open-meteo.com/v1/forecast"
    OPEN_METEO_MARINE_URL: str = "https://marine-api.open-meteo.com/v1/marine"

    EXTERNAL_TIMEOUT_SECONDS: float = 8.0
    CONTEXT_TTL_MINUTES: int = 15
    LOG_RETENTION_DAYS: int = 30
    RATE_LIMIT_MAX: int = 30
    RATE_LIMIT_WINDOW_MINUTES: int = 10
    # Sama dengan batas "online" di geotraking-platform (src/utils/vesselStatus.js)
    STALE_POSITION_HOURS: float = 3.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
