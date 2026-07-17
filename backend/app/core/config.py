"""
NeuraChat Core Configuration
Uses Pydantic Settings for type-safe environment variable management.
"""

import secrets
from typing import List, Optional, Union
from pydantic import AnyHttpUrl, PostgresDsn, RedisDsn, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # --- Application ---
    PROJECT_NAME: str = "NeuraChat"
    PROJECT_DESCRIPTION: str = (
        "Production-grade real-time AI assistant with multi-turn memory, "
        "RAG, tool calling, and conversation analytics."
    )
    VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"  # development | staging | production
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    WORKERS: int = 4
    API_V1_STR: str = "/api/v1"
    DEBUG: bool = False

    # --- Security ---
    SECRET_KEY: str = secrets.token_urlsafe(64)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    RATE_LIMIT_PER_MINUTE: int = 60
    MAX_UPLOAD_SIZE_MB: int = 50
    ALLOWED_ORIGINS: List[str] = ["http://localhost:3000", "http://localhost:8000"]

    # --- Database ---
    POSTGRES_SERVER: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "neurachat"
    POSTGRES_PASSWORD: str = "neurachat_secret"
    POSTGRES_DB: str = "neurachat"
    DATABASE_URL: Optional[str] = None
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_RECYCLE: int = 3600

    @model_validator(mode="after")
    def assemble_db_url(self) -> "Settings":
        if not self.DATABASE_URL:
            self.DATABASE_URL = (
                f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
                f"@{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
            )
        return self

    # --- Redis ---
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_PASSWORD: Optional[str] = None
    REDIS_DB: int = 0
    REDIS_URL: Optional[str] = None
    REDIS_CACHE_TTL: int = 3600
    REDIS_SESSION_TTL: int = 86400

    @model_validator(mode="after")
    def assemble_redis_url(self) -> "Settings":
        if not self.REDIS_URL:
            auth = f":{self.REDIS_PASSWORD}@" if self.REDIS_PASSWORD else ""
            self.REDIS_URL = f"redis://{auth}{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"
        return self

    # --- ChromaDB ---
    CHROMA_HOST: str = "localhost"
    CHROMA_PORT: int = 8001
    CHROMA_COLLECTION_CONVERSATIONS: str = "conversation_memories"
    CHROMA_COLLECTION_DOCUMENTS: str = "user_documents"
    CHROMA_COLLECTION_KNOWLEDGE: str = "knowledge_base"

    # --- AI / LLM ---
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    DEFAULT_MODEL: str = "gpt-4o"
    FALLBACK_MODEL: str = "gpt-4o-mini"
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    EMBEDDING_DIMENSIONS: int = 1536
    MAX_TOKENS_DEFAULT: int = 2048
    MAX_TOKENS_LONG: int = 4096
    TEMPERATURE: float = 0.7
    STREAMING_ENABLED: bool = True

    # --- Memory ---
    SHORT_TERM_MEMORY_WINDOW: int = 20       # messages in active context
    LONG_TERM_MEMORY_THRESHOLD: int = 10     # trigger summarization after N turns
    MEMORY_RETRIEVAL_TOP_K: int = 5
    MEMORY_SIMILARITY_THRESHOLD: float = 0.75
    MEMORY_COMPRESSION_ENABLED: bool = True

    # --- RAG ---
    RAG_CHUNK_SIZE: int = 512
    RAG_CHUNK_OVERLAP: int = 64
    RAG_TOP_K: int = 5
    RAG_SIMILARITY_THRESHOLD: float = 0.7
    RAG_HYBRID_SEARCH: bool = True
    RAG_RERANKING: bool = True
    ALLOWED_FILE_TYPES: List[str] = ["pdf", "txt", "md", "docx", "csv", "json"]

    # --- Celery / Workers ---
    CELERY_BROKER_URL: Optional[str] = None
    CELERY_RESULT_BACKEND: Optional[str] = None

    @model_validator(mode="after")
    def assemble_celery_urls(self) -> "Settings":
        if not self.CELERY_BROKER_URL:
            self.CELERY_BROKER_URL = self.REDIS_URL
        if not self.CELERY_RESULT_BACKEND:
            self.CELERY_RESULT_BACKEND = self.REDIS_URL
        return self

    # --- Analytics ---
    ANALYTICS_ENABLED: bool = True
    TOKEN_TRACKING_ENABLED: bool = True
    CONVERSATION_METRICS_ENABLED: bool = True

    # --- File Storage ---
    UPLOAD_DIR: str = "/tmp/neurachat/uploads"
    MAX_FILE_SIZE_BYTES: int = 52_428_800  # 50MB

    # --- Observability ---
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"
    ENABLE_METRICS: bool = True
    SENTRY_DSN: Optional[str] = None


settings = Settings()
