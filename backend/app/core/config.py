"""Typed application settings, validated once at startup.

Every other module reads configuration through ``get_settings()`` and never
touches environment variables directly. Secrets come from the environment or
the git-ignored ``.env`` file in the repository root; nothing is hardcoded.
"""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# backend/app/core/config.py -> repository root is three levels above this folder
REPO_ROOT = Path(__file__).resolve().parents[3]

# The value shipped in .env.example. It must never be used outside development.
PLACEHOLDER_SECRET_MARKER = "replace-with"  # noqa: S105 (a marker to detect, not a password)


class Settings(BaseSettings):
    """Application settings. Later phases add their own groups (see IMPLEMENTATION_PLAN.md)."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Required: there is deliberately no default, so a missing value stops startup.
    app_env: Literal["development", "test", "production"]
    database_url: str
    # Only the automated tests use this. The database it names is erased on every run.
    test_database_url: str | None = None
    jwt_secret: SecretStr = Field(min_length=32)

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173"]
    )

    # Sessions. The login cookie is HttpOnly; `cookie_secure` must be on over HTTPS.
    jwt_expiry_minutes: int = Field(default=60, ge=1, le=1440)
    cookie_secure: bool = False

    # Password reset codes issued by an Admin (conflict C-03 in IMPLEMENTATION_PLAN.md).
    reset_code_expiry_minutes: int = Field(default=60, ge=5, le=10080)

    # Sarvam AI reads speech, documents and photos (IMPLEMENTATION_PLAN.md, Section 2.3).
    # Optional here so the API can run without it; the worker refuses to start without it.
    sarvam_api_key: SecretStr | None = None
    sarvam_stt_model: str = "saaras:v4"
    # The Sarvam-hosted model that reads complaint photos (see docs/multimodal-processing.md).
    sarvam_vision_model: str = "glm5.3-flash"
    sarvam_timeout_seconds: int = Field(default=60, ge=5, le=600)
    sarvam_max_retries: int = Field(default=3, ge=0, le=6)

    # Uploaded files. The local backend is for development only; production storage is open (AD-08).
    file_storage_backend: Literal["local"] = "local"
    file_storage_path: Path = REPO_ROOT / "storage"

    # Upload limits [PC-14 proposals, accepted by the owner on 2026-12-16].
    max_images: int = Field(default=5, ge=0, le=20)
    max_image_mb: int = Field(default=10, ge=1, le=100)
    max_audio_files: int = Field(default=1, ge=0, le=5)
    max_audio_mb: int = Field(default=25, ge=1, le=200)
    max_audio_seconds: int = Field(default=300, ge=5, le=7200)
    max_documents: int = Field(default=2, ge=0, le=10)
    max_document_mb: int = Field(default=20, ge=1, le=100)
    max_document_pages: int = Field(default=20, ge=1, le=500)  # Sarvam's per-request page limit
    max_description_chars: int = Field(default=5000, ge=100, le=5000)  # the database allows 5000

    # Background worker.
    worker_poll_seconds: float = Field(default=2.0, ge=0.2, le=60)
    job_max_attempts: int = Field(default=3, ge=1, le=10)
    job_lock_seconds: int = Field(default=300, ge=30, le=7200)

    # Geocoding (AD-07: public OpenStreetMap Nominatim for light development only).
    geocoder_base_url: str = "https://nominatim.openstreetmap.org"
    geocoder_user_agent: str = "CivicFlowAI/0.1"
    geocoder_timeout_seconds: float = Field(default=5.0, ge=0.5, le=60.0)
    geocoder_min_interval_seconds: float = Field(default=1.0, ge=1.0, le=60.0)
    geocoder_cache_ttl_seconds: float = Field(default=300.0, ge=0.0, le=86400.0)
    geocoder_cache_max_entries: int = Field(default=256, ge=0, le=10000)

    # Schools, hospitals, bus stops and markets near a complaint (OpenStreetMap Overpass).
    # Blank turns the lookup off. Only coordinates are sent.
    places_lookup_url: str = "https://overpass-api.de/api/interpreter"
    places_timeout_seconds: float = Field(default=60.0, ge=1.0, le=60.0)

    # Municipal RAG knowledge base (Phase 7, AD-03).
    chroma_host: str = "localhost"
    chroma_port: int = Field(default=8001, ge=1, le=65535)
    rag_embedding_model: str = "BAAI/bge-m3"
    rag_min_vector_similarity: float = Field(default=0.47, ge=0.0, le=1.0)
    rag_min_bm25_score: float = Field(default=0.5, ge=0.0)

    # Agents & LLMs (Phase 8, AD-09). Optional at startup so tests/API run without keys.
    groq_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    llm_default_model: str = "groq:openai/gpt-oss-120b"
    llm_complaint_model: str | None = None
    llm_verification_model: str | None = None
    llm_prioritization_model: str | None = None
    llm_department_model: str | None = None
    llm_resolution_model: str | None = None
    llm_timeout_seconds: float = Field(default=45.0, ge=5.0, le=300.0)
    llm_max_retries: int = Field(default=2, ge=0, le=5)

    # [Proposed] attempt limits, counted per window. Final values are not yet decided.
    rate_limit_window_minutes: int = Field(default=15, ge=1, le=1440)
    rate_limit_attempts_per_account: int = Field(default=10, ge=1)
    rate_limit_attempts_per_ip: int = Field(default=30, ge=1)
    # Each complaint spends paid and daily-limited AI calls.
    complaint_rate_limit_per_user: int = Field(default=10, ge=1)
    # Citizen files are deleted this long after a complaint ends (scripts/apply_retention.py).
    file_retention_days: int = Field(default=180, ge=1)

    @field_validator(
        "test_database_url",
        "sarvam_api_key",
        "groq_api_key",
        "gemini_api_key",
        "anthropic_api_key",
        mode="before",
    )
    @classmethod
    def _blank_means_not_set(cls, value: object) -> object:
        """`NAME=` with nothing after it in .env means "not set", not an empty value."""
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("file_storage_path", mode="after")
    @classmethod
    def _storage_path_from_repo_root(cls, value: Path) -> Path:
        """A relative path in .env means "from the repository root", not from wherever we run."""
        return value if value.is_absolute() else REPO_ROOT / value

    @field_validator("chroma_host")
    @classmethod
    def _chroma_stays_local(cls, value: str) -> str:
        """ChromaDB has unpatched advisories, including code injection without login."""
        if value.strip().lower() not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("CHROMA_HOST must be this machine (localhost) until ChromaDB is fixed")
        return value.strip()

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        """Accept a comma-separated string such as ``http://a,http://b``."""
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("database_url", "test_database_url")
    @classmethod
    def _check_database_url(cls, value: str | None) -> str | None:
        if value is not None and not value.startswith("postgresql+psycopg://"):
            raise ValueError("Database URLs must start with 'postgresql+psycopg://'")
        return value

    @model_validator(mode="after")
    def _check_production_rules(self) -> "Settings":
        if self.app_env == "production":
            if "*" in self.allowed_origins:
                raise ValueError("ALLOWED_ORIGINS must not contain '*' in production")
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in production")
            if PLACEHOLDER_SECRET_MARKER in self.jwt_secret.get_secret_value().lower():
                raise ValueError("JWT_SECRET is still the placeholder from .env.example")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return the validated settings, created once per process."""
    return Settings()
