"""Application configuration, loaded from environment variables.

Uses python-dotenv to load a local .env file (if present) before reading
values, with sensible local-development defaults for everything so the
app can run out of the box against a local docker-compose Mongo instance.
"""
from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()


class Settings:
    mongo_uri: str = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    mongo_db_name: str = os.getenv("MONGO_DB_NAME", "risk_library")
    mongo_collection: str = os.getenv("MONGO_COLLECTION", "risks")
    app_port: int = int(os.getenv("APP_PORT", "8000"))
    app_host: str = os.getenv("APP_HOST", "0.0.0.0")

    # Comma-separated list of allowed CORS origins. Defaults to "*" for local
    # development/demo purposes only — lock this down via env var in real deployments.
    cors_origins: list[str] = [
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "*").split(",")
        if origin.strip()
    ]

    # How long (ms) to wait for the initial Mongo connection before failing fast.
    mongo_server_selection_timeout_ms: int = int(
        os.getenv("MONGO_SERVER_SELECTION_TIMEOUT_MS", "5000")
    )


settings = Settings()
