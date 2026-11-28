"""Central application configuration via Pydantic Settings."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parent.parent.parent / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    APP_NAME: str = "multimodal-caption-generator"
    APP_ENV: str = "development"
    DEBUG: bool = True
    APP_VERSION: str = "0.1.0"
    API_V1_PREFIX: str = "/api/v1"

    # Upload limits
    MAX_UPLOAD_SIZE_MB: int = 100
    MAX_REQUEST_SIZE_MB: int = 500
    MAX_IMAGE_DIMENSION: int = 10000
    MAX_IMAGE_PIXELS: int = 40_000_000
    MAX_VIDEO_DURATION_SECONDS: int = 600
    MAX_AUDIO_DURATION_SECONDS: int = 3600
    REQUEST_TIMEOUT_SECONDS: int = 180
    TRUSTED_PROXY: bool = False
    MOCK_AI_PROVIDERS: bool = False

    # Allowed media types (extensions without dot)
    ALLOWED_IMAGE_TYPES: List[str] = ["jpg", "jpeg", "png", "webp"]
    ALLOWED_VIDEO_TYPES: List[str] = ["mp4", "mov", "avi", "mkv", "webm"]
    ALLOWED_AUDIO_TYPES: List[str] = ["wav", "mp3", "m4a", "aac"]

    # Storage
    STORAGE_DIR: str = "storage"

    # Database
    DATABASE_URL: str = "sqlite:///./caption_generator.db"

    # FFmpeg
    FFMPEG_PATH: str = "ffmpeg"
    FFPROBE_PATH: str = "ffprobe"

    # CORS – explicitly support localhost and 127.0.0.1 for local frontend dev
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8080",
        "http://127.0.0.1:8080",
    ]

    # ---------------------------------------------------------------------------
    # AI Provider selection (Defaults prioritize open-source architecture)
    # ---------------------------------------------------------------------------
    VISION_PROVIDER: str = "hf-hosted"
    VIDEO_PROVIDER: str = "hf-hosted"
    AUDIO_TRANSCRIPTION_PROVIDER: str = "hf-hosted"
    AUDIO_UNDERSTANDING_PROVIDER: str = "hf-hosted"
    TEXT_GENERATION_PROVIDER: str = "hf-hosted"

    # Gemini
    GEMINI_API_KEY: str = ""
    GEMINI_ALTERNATIVE_MODEL: str = "gemini-3.6-flash"
    GEMINI_VISION_MODEL: str = "gemini-2.0-flash"
    GEMINI_VIDEO_MODEL: str = "gemini-2.0-flash"
    GEMINI_AUDIO_MODEL: str = "gemini-2.0-flash"

    # OpenAI
    OPENAI_API_KEY: str = ""
    OPENAI_WHISPER_MODEL: str = "whisper-1"
    OPENAI_VISION_MODEL: str = "gpt-4o-mini"
    OPENAI_TEXT_MODEL: str = "gpt-4o-mini"
    GEMINI_TEXT_MODEL: str = "gemini-2.0-flash"

    # ---------------------------------------------------------------------------
    # Open-Source & Hugging Face Provider settings (Phase 11)
    # ---------------------------------------------------------------------------
    HUGGINGFACE_API_KEY: str = ""
    HF_TOKEN: str = ""
    HF_EXECUTION_MODE: str = "auto"  # auto | hosted | local
    HF_VISION_MODEL: str = "Qwen/Qwen2-VL-2B-Instruct"
    HF_TEXT_MODEL: str = "Qwen/Qwen2.5-1.5B-Instruct"
    HF_AUDIO_MODEL: str = "openai/whisper-tiny"
    HF_API_BASE_URL: str = "https://router.huggingface.co/hf-inference/models"
    OPEN_SOURCE_BASE_URL: str = ""
    OPEN_SOURCE_DEVICE: str = "cpu"
    OPEN_SOURCE_PRECISION: str = "float32"

    # ---------------------------------------------------------------------------
    # Video processing limits
    # ---------------------------------------------------------------------------
    VIDEO_MAX_DURATION_SECONDS: int = 600          # 10 minutes
    VIDEO_MAX_FRAMES: int = 50
    VIDEO_FRAME_INTERVAL_SECONDS: float = 5.0
    VIDEO_SCENE_CHANGE_THRESHOLD: float = 0.3
    VIDEO_FRAME_WIDTH: int = 1280
    VIDEO_PROCESSING_TIMEOUT_SECONDS: int = 300

    @field_validator("APP_ENV")
    @classmethod
    def validate_env(cls, v: str) -> str:
        allowed = {"development", "staging", "production"}
        if v not in allowed:
            raise ValueError(f"APP_ENV must be one of {allowed}")
        return v

    @model_validator(mode="after")
    def ensure_storage_dir(self) -> "Settings":
        Path(self.STORAGE_DIR).mkdir(parents=True, exist_ok=True)
        return self

    @model_validator(mode="after")
    def validate_production_origins(self) -> "Settings":
        if self.is_production and "*" in self.CORS_ORIGINS:
            raise ValueError("CORS_ORIGINS must not contain '*' in production.")
        if self.is_production and self.MOCK_AI_PROVIDERS:
            raise ValueError("MOCK_AI_PROVIDERS must not be enabled in production.")
        return self

    @property
    def hf_api_token(self) -> str:
        return self.HUGGINGFACE_API_KEY or self.HF_TOKEN

    @property
    def max_upload_size_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def all_allowed_extensions(self) -> set[str]:
        return set(
            self.ALLOWED_IMAGE_TYPES
            + self.ALLOWED_VIDEO_TYPES
            + self.ALLOWED_AUDIO_TYPES
        )

    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
