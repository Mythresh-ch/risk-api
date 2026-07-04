"""Route handlers for the /risks resource.

Route handlers stay thin: they parse/validate path & query params, delegate
to app.crud for DB access, and shape the HTTP response. Business validation
of payload fields lives in app.models (Pydantic).
"""
from __future__ import annotations

from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, HTTPException, Query, status
from motor.motor_asyncio import AsyncIOMotorCollection
from fastapi import Depends

from app import crud
from app.database import get_risks_collection
from app.models import (
    DeleteConfirmation,
    RiskArchetype,
    RiskCreate,
    RiskResponse,
    RiskUpdate,
    Severity,
)

router = APIRouter(prefix="/risks", tags=["risks"])


def _parse_object_id(risk_id: str) -> ObjectId:
    """Parse a path-param risk_id into an ObjectId, or raise a 400 (not 500)."""
    if not ObjectId.is_valid(risk_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"'{risk_id}' is not a valid risk id.",
        )
    return ObjectId(risk_id)


def _not_found(risk_id: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Risk with id '{risk_id}' was not found.",
    )


@router.post("", response_model=RiskResponse, status_code=status.HTTP_201_CREATED)
async def create_risk(
    risk: RiskCreate,
    collection: AsyncIOMotorCollection = Depends(get_risks_collection),
) -> RiskResponse:
    created = await crud.create_risk(collection, risk)
    return RiskResponse.from_mongo(created)


@router.get("", response_model=list[RiskResponse])
async def list_risks(
    archetype: Optional[RiskArchetype] = Query(default=None),
    severity: Optional[Severity] = Query(default=None),
    collection: AsyncIOMotorCollection = Depends(get_risks_collection),
) -> list[RiskResponse]:
    archetype_value = archetype.value if archetype is not None else None
    severity_value = severity.value if severity is not None else None
    documents = await crud.list_risks(collection, archetype_value, severity_value)
    return [RiskResponse.from_mongo(document) for document in documents]


@router.get("/search", response_model=list[RiskResponse])
async def search_risks(
    archetype: Optional[RiskArchetype] = Query(default=None),
    severity: Optional[Severity] = Query(default=None),
    collection: AsyncIOMotorCollection = Depends(get_risks_collection),
) -> list[RiskResponse]:
    """Explicit alias for GET /risks with the same archetype/severity filters."""
    return await list_risks(archetype=archetype, severity=severity, collection=collection)


@router.get("/{risk_id}", response_model=RiskResponse)
async def get_risk(
    risk_id: str,
    collection: AsyncIOMotorCollection = Depends(get_risks_collection),
) -> RiskResponse:
    object_id = _parse_object_id(risk_id)
    document = await crud.get_risk_by_id(collection, object_id)
    if document is None:
        raise _not_found(risk_id)
    return RiskResponse.from_mongo(document)


@router.patch("/{risk_id}", response_model=RiskResponse)
async def update_risk(
    risk_id: str,
    update: RiskUpdate,
    collection: AsyncIOMotorCollection = Depends(get_risks_collection),
) -> RiskResponse:
    object_id = _parse_object_id(risk_id)
    update_data = update.as_update_dict()
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Update body must contain at least one field to update.",
        )

    existing = await crud.get_risk_by_id(collection, object_id)
    if existing is None:
        raise _not_found(risk_id)

    updated = await crud.update_risk(collection, object_id, update_data)
    assert updated is not None
    return RiskResponse.from_mongo(updated)


@router.delete("/{risk_id}", response_model=DeleteConfirmation)
async def delete_risk(
    risk_id: str,
    collection: AsyncIOMotorCollection = Depends(get_risks_collection),
) -> DeleteConfirmation:
    object_id = _parse_object_id(risk_id)
    existing = await crud.get_risk_by_id(collection, object_id)
    if existing is None:
        raise _not_found(risk_id)

    deleted = await crud.delete_risk(collection, object_id)
    assert deleted
    return DeleteConfirmation(id=risk_id, deleted=True)
