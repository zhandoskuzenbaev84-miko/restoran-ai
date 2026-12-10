"""Ilova sozlamalari."""

import os
from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Muhit o'zgaruvchilari orqali boshqariladigan sozlamalar."""

    llm_provider: str = "auto"  # auto | gemini | openai | local
    gemini_api_key: str = ""
    openai_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    openai_model: str = "gpt-4o-mini"

    tts_enabled: bool = True
    tts_voice_uz: str = "uz-UZ-MadinaNeural"
    tts_voice_ru: str = "ru-RU-SvetlanaNeural"
    tts_voice_en: str = "en-US-JennyNeural"

    database_path: str = "data/restaurant.db"
    restaurant_name: str = "Choyxona AI"

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def source_db_path(self) -> Path:
        """Lokal loyihadagi asl SQLite fayl manzilini qaytaradi."""
        path = Path(self.database_path)
        if not path.is_absolute():
            path = BASE_DIR / path
        return path

    @property
    def resolved_db_path(self) -> Path:
        path = self.source_db_path
        if os.getenv("VERCEL"):
            return Path("/tmp") / path.name
        return path

    @property
    def active_llm_provider(self) -> str:
        provider = self.llm_provider.lower().strip()
        if provider == "gemini" and self.gemini_api_key:
            return "gemini"
        if provider == "openai" and self.openai_api_key:
            return "openai"
        if provider == "auto":
            if self.gemini_api_key:
                return "gemini"
            if self.openai_api_key:
                return "openai"
        return "local"


@lru_cache
def get_settings() -> Settings:
    return Settings()
