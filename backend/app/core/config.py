from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):

    APP_NAME: str = "Dellivery NDR Rescue"
    APP_VERSION: str = "0.1.0"
    APP_ENV: str = "development"

    FRONTEND_URL: str = "http://localhost:5173"

    DATABASE_URL: SecretStr = SecretStr("")

    TMS_BASE_URL: str = ""
    TMS_API_KEY: SecretStr = SecretStr("")

    GNANI_API_KEY: SecretStr = SecretStr("")
    GNANI_BASE_URL: str = "https://api.vachana.ai/v1"
    GNANI_MODEL: str = "evon-v3.5"

    GROQ_API_KEY: SecretStr = SecretStr("")
    GROQ_MODEL: str = "openai/gpt-oss-20b"

    LLM_PRIMARY_PROVIDER: str = "gnani"
    LLM_FALLBACK_PROVIDER: str = "groq"
    LLM_TIMEOUT_SECONDS: float = 15.0

    CUSTOMER_HASH_SECRET: SecretStr = SecretStr("")

    REDIS_URL: str = "redis://localhost:6379/0"
    TMS_RATE_LIMIT: int = 25
    TMS_MAX_RETRIES: int = 3

    ENABLE_EVAL_ROUTES: bool = False
    EVAL_KEY_ENCRYPTION_KEY: SecretStr = SecretStr("")

    # Background worker
    WORKER_ENABLED: bool = False

    WORKER_POLL_SECONDS: int = 300
    WORKER_TICK_SECONDS: int = 30

    WORKER_CONTACT_BATCH_SIZE: int = 5
    WORKER_JOB_BATCH_SIZE: int = 20

    WORKER_REMINDER_MINUTES: int = 60
    WORKER_HANDOFF_MINUTES: int = 60

    WORKER_AUTO_RECOVER: bool = False
    WORKER_RECOVERY_MAX_ATTEMPTS: int = 3

    # Operations console security
    OPS_API_TOKEN: SecretStr = SecretStr("")
    OPS_DEMO_ENABLED: bool = False

    # Customer channel security
    CHAT_TOKEN_SECRET: SecretStr = SecretStr("")
    CHAT_TOKEN_TTL_SECONDS: int = 28800

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()