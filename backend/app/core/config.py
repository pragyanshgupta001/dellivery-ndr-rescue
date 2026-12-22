from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):

    APP_NAME: str = "Dellivery NDR Rescue"
    APP_VERSION: str = "0.1.0"
    APP_ENV: str = "development"

    FRONTEND_URL: str = "http://localhost:5173"

    MONGODB_URI: SecretStr = SecretStr("")
    MONGODB_DB_NAME: str = "dellivery_ndr_rescue"

    TMS_BASE_URL: str = ""
    TMS_API_KEY: SecretStr = SecretStr("")

    GROQ_API_KEY: SecretStr = SecretStr("")

    REDIS_URL: str = "redis://localhost:6379/0"

    ENABLE_EVAL_ROUTES: bool = False

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()