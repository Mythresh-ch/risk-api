"""Database access functions for Risk documents, kept separate from route handlers.

All functions here are async and use Motor exclusively — no blocking pymongo
calls. Callers are responsible for validating any ObjectId strings before
calling functions that take a risk_id (see app.routers.risks for that check).
"""
from __future__ import annotations

from typing import Any, Optional

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorCollection

from app.models import RiskCreate, RiskUpdate, utcnow


async def create_risk(collection: AsyncIOMotorCollection, risk: RiskCreate) -> dict[str, Any]:
    now = utcnow()
    document = risk.model_dump()
    document["created_at"] = now
    document["updated_at"] = now
    result = await collection.insert_one(document)
    created = await collection.find_one({"_id": result.inserted_id})
    assert created is not None
    return created


async def get_risk_by_id(
    collection: AsyncIOMotorCollection, risk_id: ObjectId
) -> Optional[dict[str, Any]]:
    return await collection.find_one({"_id": risk_id})


async def list_risks(
    collection: AsyncIOMotorCollection,
    archetype: Optional[str] = None,
    severity: Optional[str] = None,
) -> list[dict[str, Any]]:
    query: dict[str, Any] = {}
    if archetype is not None:
        query["archetype"] = archetype
    if severity is not None:
        query["severity"] = severity

    cursor = collection.find(query).sort("created_at", -1)
    return [document async for document in cursor]


async def update_risk(
    collection: AsyncIOMotorCollection, risk_id: ObjectId, update_data: dict[str, Any]
) -> Optional[dict[str, Any]]:
    update_data = dict(update_data)
    update_data["updated_at"] = utcnow()
    await collection.update_one({"_id": risk_id}, {"$set": update_data})
    return await collection.find_one({"_id": risk_id})


async def delete_risk(collection: AsyncIOMotorCollection, risk_id: ObjectId) -> bool:
    result = await collection.delete_one({"_id": risk_id})
    return result.deleted_count == 1
