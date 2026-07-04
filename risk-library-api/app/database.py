"""Motor (async MongoDB driver) client/connection setup.

Exposes a single AsyncIOMotorClient instance and helpers to connect on
startup (failing fast with a clear message if Mongo is unreachable) and
to disconnect cleanly on shutdown.
"""
from __future__ import annotations

import logging

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorCollection, AsyncIOMotorDatabase
from pymongo.errors import PyMongoError

from app.config import settings

logger = logging.getLogger("risk_library.database")


class Database:
    client: AsyncIOMotorClient | None = None
    db: AsyncIOMotorDatabase | None = None

    def get_risks_collection(self) -> AsyncIOMotorCollection:
        if self.db is None:
            raise RuntimeError("Database is not connected yet.")
        return self.db[settings.mongo_collection]


db_wrapper = Database()


async def connect_to_mongo() -> None:
    """Establish the Mongo connection and verify it with a ping.

    Fails fast (raises) if Mongo is unreachable so the app does not start
    in a half-broken state and hang on the first request instead.
    """
    logger.info("Connecting to MongoDB at %s ...", settings.mongo_uri)
    client: AsyncIOMotorClient = AsyncIOMotorClient(
        settings.mongo_uri,
        serverSelectionTimeoutMS=settings.mongo_server_selection_timeout_ms,
    )
    try:
        await client.admin.command("ping")
    except PyMongoError as exc:
        logger.error("Failed to connect to MongoDB: %s", exc)
        client.close()
        raise RuntimeError(
            f"Could not connect to MongoDB at '{settings.mongo_uri}'. "
            "Ensure the database is running (e.g. `docker-compose up -d`) "
            "and MONGO_URI is configured correctly."
        ) from exc

    db_wrapper.client = client
    db_wrapper.db = client[settings.mongo_db_name]

    await db_wrapper.get_risks_collection().create_index("title")
    await db_wrapper.get_risks_collection().create_index("archetype")
    await db_wrapper.get_risks_collection().create_index("severity")

    logger.info("Connected to MongoDB database '%s'.", settings.mongo_db_name)


async def close_mongo_connection() -> None:
    if db_wrapper.client is not None:
        db_wrapper.client.close()
        logger.info("MongoDB connection closed.")


async def ping_mongo() -> bool:
    """Used by the /health endpoint to verify the DB is actually reachable."""
    if db_wrapper.client is None:
        return False
    try:
        await db_wrapper.client.admin.command("ping")
        return True
    except PyMongoError:
        return False


def get_risks_collection() -> AsyncIOMotorCollection:
    """FastAPI dependency for handlers/CRUD functions that need the collection."""
    return db_wrapper.get_risks_collection()
