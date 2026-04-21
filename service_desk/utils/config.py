"""
Compatibility configuration module for the service desk package.

This mirrors the repo-level settings object so imports like
``from utils.config import settings`` keep working when ``service_desk``
is placed ahead of the repository root on ``sys.path``.
"""

import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings:
    # Application
    APP_NAME: str = os.getenv("APP_NAME", "Internal Service Desk")
    APP_VERSION: str = os.getenv("APP_VERSION", "1.0.0")
    DEBUG: str = os.getenv("DEBUG", "True")

    # LLM Provider
    GEMINI_API_KEY: Optional[str] = os.getenv("GEMINI_API_KEY")
    OLLAMA_API_KEY: Optional[str] = os.getenv("OLLAMA_API_KEY")
    OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "llama2")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "gemini-1.5-flash")
    LLM_TEMPERATURE: float = float(os.getenv("LLM_TEMPERATURE", "0.2"))
    LLM_MAX_TOKENS: int = int(os.getenv("LLM_MAX_TOKENS", "2048"))

    # Web Research
    SERPER_API_KEY: Optional[str] = os.getenv("SERPER_API_KEY")
    USE_DUCKDUCKGO: bool = os.getenv("USE_DUCKDUCKGO", "True").lower() == "true"

    # Database
    DATABASE_URL: str = os.getenv("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'service_desk.db').as_posix()}")

    # Paths
    DATA_DIR: Path = BASE_DIR / "data"
    DATA_RAW_DIR: Path = BASE_DIR / "data" / "raw"
    UPLOADS_DIR: Path = BASE_DIR / "data" / "uploads"
    REPORTS_DIR: Path = BASE_DIR / "data" / "reports"
    MODELS_DIR: Path = BASE_DIR / "models"
    SAVED_MODELS_DIR: Path = BASE_DIR / "ml" / "saved_models"

    @property
    def using_gemini(self) -> bool:
        return bool(self.GEMINI_API_KEY)

    @property
    def using_ollama(self) -> bool:
        return bool(self.OLLAMA_API_KEY)

    @property
    def active_llm_key(self) -> Optional[str]:
        return self.GEMINI_API_KEY or self.OLLAMA_API_KEY


settings = Settings()
config = settings
