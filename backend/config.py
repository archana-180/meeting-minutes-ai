"""Central configuration. Values are read from the .env file in the project root."""
import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(ROOT / ".env"), extra="ignore")

    DATABASE_URL: str = "postgresql+psycopg2://mm_user:mm_password@localhost:5432/meeting_minutes"
    REDIS_URL: str = "redis://localhost:6379/0"
    SECRET_KEY: str = "change-me"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    STORAGE_DIR: str = "storage"
    MAX_UPLOAD_MB: int = 500

    HF_TOKEN: str = ""
    DEVICE: str = "auto"                      # auto | cpu | cuda
    WHISPER_MODEL: str = "small"              # tiny | base | small | medium | large-v3
    WHISPER_LANGUAGE: str = ""                # empty = auto-detect (e.g. "en")
    DIARIZATION_ENABLED: bool = True
    SUMMARY_MODEL: str = "sshleifer/distilbart-cnn-12-6"
    LLM_MODEL: str = "Qwen/Qwen2.5-1.5B-Instruct"
    HF_HOME: str = "storage/models"

    def _abs(self, p: str) -> Path:
        path = Path(p)
        return path if path.is_absolute() else ROOT / path

    @property
    def storage_path(self) -> Path:
        return self._abs(self.STORAGE_DIR)

    @property
    def audio_dir(self) -> Path:
        return self.storage_path / "audio"

    @property
    def export_dir(self) -> Path:
        return self.storage_path / "exports"

    @property
    def work_dir(self) -> Path:
        return self.storage_path / "work"

    @property
    def models_dir(self) -> Path:
        return self._abs(self.HF_HOME)

    @property
    def cors_list(self) -> list:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    # Keep every downloaded model inside the project folder (must be set before importing transformers).
    os.environ.setdefault("HF_HOME", str(s.models_dir))
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    if s.HF_TOKEN:
        os.environ.setdefault("HF_TOKEN", s.HF_TOKEN)
    for d in (s.audio_dir, s.export_dir, s.work_dir, s.models_dir):
        d.mkdir(parents=True, exist_ok=True)
    return s


settings = get_settings()
