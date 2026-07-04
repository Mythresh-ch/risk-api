"""Pydantic v2 schemas and enums for the Risk Library API.

Separate models are used for each stage of the object's lifecycle:
- RiskCreate:   inbound payload for creating a risk (no id/timestamps).
- RiskUpdate:   inbound payload for partial updates (all fields optional).
- RiskInDB:     internal representation as stored in MongoDB.
- RiskResponse: outbound representation returned to API clients.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Annotated, Any, Optional

from bson import ObjectId
from bson.errors import InvalidId
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator


def _validate_object_id(value: Any) -> str:
    """Coerce a bson.ObjectId (or valid hex string) into a plain string."""
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, str) and ObjectId.is_valid(value):
        return value
    raise ValueError("Invalid ObjectId")


# A string field that accepts a bson.ObjectId or a valid ObjectId hex string
# on the way in, and is always a plain str on the way out (never a raw ObjectId).
PyObjectId = Annotated[str, BeforeValidator(_validate_object_id)]


class RiskArchetype(str, Enum):
    RAG = "RAG"
    AGENTIC = "Agentic"
    FINE_TUNED = "Fine-tuned"
    MULTI_AGENT = "Multi-agent"
    CLASSICAL_ML = "Classical ML"


class Severity(str, Enum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"
    CRITICAL = "Critical"


class Likelihood(str, Enum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"


def _strip_and_require_non_blank(value: str, field_name: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_name} must not be blank")
    return stripped


class RiskBase(BaseModel):
    """Fields shared across create/update/response models."""

    model_config = ConfigDict(use_enum_values=True)

    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=10)
    archetype: RiskArchetype
    severity: Severity
    likelihood: Likelihood
    category: str = Field(..., min_length=1)
    mitigation: str = Field(..., min_length=10)
    owner: Optional[str] = None
    tags: list[str] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        return _strip_and_require_non_blank(v, "title")

    @field_validator("description")
    @classmethod
    def validate_description(cls, v: str) -> str:
        return _strip_and_require_non_blank(v, "description")

    @field_validator("category")
    @classmethod
    def validate_category(cls, v: str) -> str:
        return _strip_and_require_non_blank(v, "category")

    @field_validator("mitigation")
    @classmethod
    def validate_mitigation(cls, v: str) -> str:
        return _strip_and_require_non_blank(v, "mitigation")

    @field_validator("owner")
    @classmethod
    def validate_owner(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        stripped = v.strip()
        if not stripped:
            raise ValueError("owner must not be blank")
        return stripped

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, v: list[str]) -> list[str]:
        cleaned = []
        for tag in v:
            stripped = tag.strip()
            if not stripped:
                raise ValueError("tags must not contain blank entries")
            cleaned.append(stripped)
        return cleaned


class RiskCreate(RiskBase):
    """Payload for POST /risks — all fields required except owner/tags."""


class RiskUpdate(BaseModel):
    """Payload for PATCH /risks/{id} — every field optional for partial updates."""

    model_config = ConfigDict(use_enum_values=True)

    title: Optional[str] = Field(default=None, min_length=3, max_length=200)
    description: Optional[str] = Field(default=None, min_length=10)
    archetype: Optional[RiskArchetype] = None
    severity: Optional[Severity] = None
    likelihood: Optional[Likelihood] = None
    category: Optional[str] = Field(default=None, min_length=1)
    mitigation: Optional[str] = Field(default=None, min_length=10)
    owner: Optional[str] = None
    tags: Optional[list[str]] = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: Optional[str]) -> Optional[str]:
        return _strip_and_require_non_blank(v, "title") if v is not None else v

    @field_validator("description")
    @classmethod
    def validate_description(cls, v: Optional[str]) -> Optional[str]:
        return _strip_and_require_non_blank(v, "description") if v is not None else v

    @field_validator("category")
    @classmethod
    def validate_category(cls, v: Optional[str]) -> Optional[str]:
        return _strip_and_require_non_blank(v, "category") if v is not None else v

    @field_validator("mitigation")
    @classmethod
    def validate_mitigation(cls, v: Optional[str]) -> Optional[str]:
        return _strip_and_require_non_blank(v, "mitigation") if v is not None else v

    @field_validator("owner")
    @classmethod
    def validate_owner(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        stripped = v.strip()
        if not stripped:
            raise ValueError("owner must not be blank")
        return stripped

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, v: Optional[list[str]]) -> Optional[list[str]]:
        if v is None:
            return v
        cleaned = []
        for tag in v:
            stripped = tag.strip()
            if not stripped:
                raise ValueError("tags must not contain blank entries")
            cleaned.append(stripped)
        return cleaned

    def as_update_dict(self) -> dict[str, Any]:
        """Return only the fields the client actually provided (exclude unset)."""
        return self.model_dump(exclude_unset=True)


class RiskInDB(RiskBase):
    """Internal representation of a risk document as stored in MongoDB."""

    model_config = ConfigDict(populate_by_name=True, use_enum_values=True)

    id: PyObjectId = Field(alias="_id")
    created_at: datetime
    updated_at: datetime


class RiskResponse(RiskBase):
    """Representation of a risk returned to API clients."""

    model_config = ConfigDict(use_enum_values=True)

    id: str
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_mongo(cls, document: dict[str, Any]) -> "RiskResponse":
        data = dict(document)
        data["id"] = str(data.pop("_id"))
        return cls(**data)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ErrorResponse(BaseModel):
    """Consistent error envelope used by every error path in the API."""

    error: str
    detail: Any = None


class DeleteConfirmation(BaseModel):
    id: str
    deleted: bool = True


class HealthResponse(BaseModel):
    status: str
    mongo_connected: bool
