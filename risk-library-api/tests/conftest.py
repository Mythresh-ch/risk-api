"""Shared pytest fixtures.

Tests exercise the real FastAPI app and routing/validation/error-handling
logic end-to-end over HTTP (via httpx), but swap the Mongo collection
dependency for an in-memory mongomock collection so the suite runs without
requiring a live MongoDB instance. This keeps startup fast and hermetic
while still exercising the exact same route handlers, Pydantic models, and
CRUD functions used in production.
"""
from __future__ import annotations

from typing import AsyncIterator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from mongomock_motor import AsyncMongoMockClient

from app.database import get_risks_collection
from app.main import app


@pytest_asyncio.fixture
async def client() -> AsyncIterator[AsyncClient]:
    mock_client = AsyncMongoMockClient()
    mock_collection = mock_client["risk_library_test"]["risks"]

    app.dependency_overrides[get_risks_collection] = lambda: mock_collection

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


@pytest.fixture
def valid_risk_payload() -> dict:
    return {
        "title": "Uncontrolled Tool Invocation",
        "description": "An agent invokes tools beyond the scope the user intended.",
        "archetype": "Agentic",
        "severity": "Critical",
        "likelihood": "Medium",
        "category": "Tool Misuse",
        "mitigation": "Require human-in-the-loop confirmation for high-impact tool calls.",
        "owner": "Agent Platform Team",
        "tags": ["tool-use", "autonomy"],
    }
