"""Application settings, read once from the environment and the .env file."""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BASE_DIR.parent
load_dotenv(BASE_DIR / ".env")
load_dotenv(PROJECT_DIR / ".env")


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    llm_provider: str
    gemini_api_key: str
    gemini_model: str
    ollama_url: str
    ollama_model: str
    ollama_timeout: int
    jwt_secret: str
    jwt_hours: int
    data_dir: Path
    files_dir: Path
    db_url: str
    max_retries: int
    prompts_per_hour: int
    sandbox_timeout: int
    sandbox_memory_mb: int
    video_max_seconds: int
    ffmpeg_timeout: int
    frontend_dist: Path


def load_settings() -> Settings:
    data_dir = Path(os.getenv("DATA_DIR", PROJECT_DIR / "data"))
    data_dir.mkdir(parents=True, exist_ok=True)
    files_dir = data_dir / "files"
    files_dir.mkdir(parents=True, exist_ok=True)
    return Settings(
        llm_provider=os.getenv("LLM_PROVIDER", "gemini").strip().lower(),
        gemini_api_key=os.getenv("GEMINI_API_KEY") or os.getenv("Gemini_API", ""),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite"),
        ollama_url=os.getenv("OLLAMA_URL", "http://127.0.0.1:11434"),
        ollama_model=os.getenv("OLLAMA_MODEL", "llama3.2:3b"),
        ollama_timeout=_int("OLLAMA_TIMEOUT", 300),
        jwt_secret=os.getenv("JWT_SECRET", ""),
        jwt_hours=_int("JWT_HOURS", 24),
        data_dir=data_dir,
        files_dir=files_dir,
        db_url=os.getenv("DATABASE_URL", f"sqlite:///{(data_dir / 'app.db').as_posix()}"),
        max_retries=_int("MAX_RETRIES", 2),
        prompts_per_hour=_int("PROMPTS_PER_HOUR", 30),
        sandbox_timeout=_int("SANDBOX_TIMEOUT", 20),
        sandbox_memory_mb=_int("SANDBOX_MEMORY_MB", 512),
        video_max_seconds=_int("VIDEO_MAX_SECONDS", 10),
        ffmpeg_timeout=_int("FFMPEG_TIMEOUT", 60),
        frontend_dist=PROJECT_DIR / "frontend" / "dist",
    )
