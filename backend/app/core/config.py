"""
Central application configuration.

All settings are loaded from environment variables (see .env.example).
Nothing here is hard-coded so the service can be re-pointed at a different
database / auth issuer when it is integrated into the larger
AI Internship Simulator platform.
"""
from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic import Field, model_validator

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    DATABASE_URL: str = "postgresql+psycopg://postgres:postgres@localhost:5432/ai_internship"

    # Auth (validation only — tokens are issued by the parent platform / Module 1)
    JWT_SECRET_KEY: str = "change-me-to-the-shared-signing-secret"
    JWT_ALGORITHM: str = "HS256"

    # AI provider
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_REQUEST_TIMEOUT_SECONDS: float = Field(default=20, gt=0, le=20)
    GEMINI_STRUCTURED_TIMEOUT_SECONDS: float = Field(default=45, gt=0, le=45)
    # Baseline generation emits 24 full MCQs in one structured response. The
    # original 8192-token cap left little headroom on larger custom stacks.
    GEMINI_BASELINE_MAX_OUTPUT_TOKENS: int = Field(default=16384, ge=8192, le=32768)

    # App
    ENVIRONMENT: str = "development"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"
    # Regex fallback so local dev servers keep working when Vite falls back to
    # another port (e.g. http://localhost:5174). Loopback only; the explicit
    # CORS_ORIGINS list above remains the primary allow-list.
    CORS_ORIGIN_REGEX: str = r"http://(localhost|127\.0\.0\.1)(:\d+)?"

    # File Upload
    MAX_UPLOAD_SIZE_MB: int = 50
    # Dynamic simulations plan one core task per sprint and allow a bounded
    # number of evidence-backed follow-up tasks within that sprint.
    MAX_DYNAMIC_TASKS_PER_SPRINT: int = Field(default=3, gt=0)
    ALLOWED_UPLOAD_EXTENSIONS: str = ".py,.js,.ts,.jsx,.tsx,.json,.yaml,.yml,.md,.txt,.csv,.zip,.pdf,.png,.jpg,.jpeg,.gif,.html,.css,.sql,.sh,.dockerfile,.toml,.ini,.cfg,.conf,.xml,.java,.kt,.rb,.go,.rs,.cs,.php,.swift,.scala,.clj,.hs,.ml,.fs,.vb,.pl,.r,.m,.lua,.dart,.elm,.ex,.exs,.erl,.hrl,.pp,.tf,.tfvars,.hcl,.nomad,.helm,.k8s,.yaml"
    UPLOAD_DIRECTORY: str = "storage/submissions"

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @model_validator(mode="after")
    def production_security(self):
        if self.ENVIRONMENT.lower() == "production":
            if len(self.JWT_SECRET_KEY) < 32 or self.JWT_SECRET_KEY == type(self).model_fields["JWT_SECRET_KEY"].default:
                raise ValueError("Production requires a private JWT signing secret of at least 32 characters")
            if not self.cors_origins_list or any(not origin.startswith("https://") or "*" in origin
                                                 for origin in self.cors_origins_list):
                raise ValueError("Production CORS requires explicit HTTPS origins")
        return self

    @property
    def max_upload_size_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def allowed_extensions_list(self) -> List[str]:
        return [ext.strip().lower() for ext in self.ALLOWED_UPLOAD_EXTENSIONS.split(",") if ext.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
