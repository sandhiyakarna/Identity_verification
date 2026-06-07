"""
Environment parser & Secret Manager for VeriVote-AI
"""
from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional
import secrets


class Settings(BaseSettings):
    # App
    app_name: str = "VeriVote-AI"
    app_version: str = "1.0.0"
    environment: str = Field(default="development", env="ENVIRONMENT")
    log_level: str = Field(default="INFO", env="LOG_LEVEL")
    debug: bool = Field(default=False, env="DEBUG")

    # Security
    secret_key: str = Field(default_factory=lambda: secrets.token_hex(32), env="SECRET_KEY")
    jwt_algorithm: str = Field(default="HS256", env="JWT_ALGORITHM")
    access_token_expire_minutes: int = Field(default=480, env="ACCESS_TOKEN_EXPIRE_MINUTES")

    # PostgreSQL
    database_url: str = Field(
        default="postgresql+asyncpg://localhost/verivote",
        env="DATABASE_URL"
    )

    # SQLite (offline local cache)
    sqlite_url: str = Field(default="sqlite+aiosqlite:///./verivote_local.db", env="SQLITE_URL")

    # MongoDB (telemetry)
    mongodb_url: str = Field(
        default="mongodb://localhost:27017/verivote_telemetry",
        env="MONGODB_URL"
    )
    mongodb_db: str = Field(default="verivote_telemetry", env="MONGODB_DB")

    # Redis
    redis_url: str = Field(default="redis://localhost:6379", env="REDIS_URL")

    # AI / ML Thresholds
    liveness_threshold: float = Field(default=50.0, env="LIVENESS_THRESHOLD")
    face_match_threshold: float = Field(default=0.65, env="FACE_MATCH_THRESHOLD")
    max_workers: int = Field(default=4, env="MAX_WORKERS")

    # Model paths
    mobilenet_model_path: str = Field(
        default="app/models/specialized_mobilenet.onnx",
        env="MOBILENET_MODEL_PATH"
    )
    midas_model_path: str = Field(
        default="app/models/midas_small_int8.onnx",
        env="MIDAS_MODEL_PATH"
    )
    arcface_model_path: str = Field(
        default="app/models/arcface_512d.onnx",
        env="ARCFACE_MODEL_PATH"
    )

    # CORS
    allowed_origins: list[str] = Field(
        default=["http://localhost:3000", "http://localhost:3001"],
        env="ALLOWED_ORIGINS"
    )

    # Rate limiting
    rate_limit_requests: int = Field(default=100, env="RATE_LIMIT_REQUESTS")
    rate_limit_window: int = Field(default=60, env="RATE_LIMIT_WINDOW")

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


settings = Settings()
