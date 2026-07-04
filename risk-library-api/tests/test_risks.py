"""Tests covering the /risks CRUD lifecycle, validation, and error handling."""
from __future__ import annotations

import pytest
from httpx import AsyncClient


async def test_create_risk_success(client: AsyncClient, valid_risk_payload: dict) -> None:
    response = await client.post("/risks", json=valid_risk_payload)
    assert response.status_code == 201
    body = response.json()
    assert body["title"] == valid_risk_payload["title"]
    assert body["archetype"] == "Agentic"
    assert "id" in body
    assert "created_at" in body
    assert "updated_at" in body


async def test_create_risk_strips_whitespace(client: AsyncClient, valid_risk_payload: dict) -> None:
    payload = dict(valid_risk_payload, title="  Padded Title  ")
    response = await client.post("/risks", json=payload)
    assert response.status_code == 201
    assert response.json()["title"] == "Padded Title"


@pytest.mark.parametrize(
    "field,bad_value",
    [
        ("title", "ab"),  # below min_length 3
        ("title", "   "),  # blank after strip
        ("description", "short"),  # below min_length 10
        ("mitigation", "short"),  # below min_length 10
        ("archetype", "NotARealArchetype"),  # invalid enum
        ("severity", "Extreme"),  # invalid enum
    ],
)
async def test_create_risk_validation_failure_returns_400(
    client: AsyncClient, valid_risk_payload: dict, field: str, bad_value: str
) -> None:
    payload = dict(valid_risk_payload, **{field: bad_value})
    response = await client.post("/risks", json=payload)
    assert response.status_code == 400
    body = response.json()
    assert body["error"] == "Validation failed"
    assert isinstance(body["detail"], list)
    assert any(field in item["field"] for item in body["detail"])


async def test_create_risk_missing_required_field_returns_400(
    client: AsyncClient, valid_risk_payload: dict
) -> None:
    payload = dict(valid_risk_payload)
    del payload["category"]
    response = await client.post("/risks", json=payload)
    assert response.status_code == 400
    assert response.json()["error"] == "Validation failed"


async def test_full_crud_lifecycle(client: AsyncClient, valid_risk_payload: dict) -> None:
    # Create
    create_response = await client.post("/risks", json=valid_risk_payload)
    assert create_response.status_code == 201
    risk_id = create_response.json()["id"]

    # Get
    get_response = await client.get(f"/risks/{risk_id}")
    assert get_response.status_code == 200
    assert get_response.json()["id"] == risk_id

    # Update (partial)
    update_response = await client.patch(
        f"/risks/{risk_id}", json={"severity": "Low", "owner": "Updated Owner"}
    )
    assert update_response.status_code == 200
    updated_body = update_response.json()
    assert updated_body["severity"] == "Low"
    assert updated_body["owner"] == "Updated Owner"
    assert updated_body["title"] == valid_risk_payload["title"]  # untouched field preserved

    # Delete
    delete_response = await client.delete(f"/risks/{risk_id}")
    assert delete_response.status_code == 200
    assert delete_response.json() == {"id": risk_id, "deleted": True}

    # Verify 404 after delete
    get_after_delete = await client.get(f"/risks/{risk_id}")
    assert get_after_delete.status_code == 404
    assert "error" in get_after_delete.json()


async def test_get_risk_invalid_object_id_returns_400(client: AsyncClient) -> None:
    response = await client.get("/risks/not-a-valid-object-id")
    assert response.status_code == 400
    body = response.json()
    assert "error" in body


async def test_get_risk_not_found_returns_404(client: AsyncClient) -> None:
    # Well-formed ObjectId that does not exist in the collection.
    response = await client.get("/risks/64b64b64b64b64b64b64b64b")
    assert response.status_code == 404
    body = response.json()
    assert "error" in body


async def test_patch_empty_body_returns_400(client: AsyncClient, valid_risk_payload: dict) -> None:
    create_response = await client.post("/risks", json=valid_risk_payload)
    risk_id = create_response.json()["id"]

    response = await client.patch(f"/risks/{risk_id}", json={})
    assert response.status_code == 400
    assert "error" in response.json()


async def test_patch_nonexistent_risk_returns_404(client: AsyncClient) -> None:
    response = await client.patch(
        "/risks/64b64b64b64b64b64b64b64b", json={"severity": "High"}
    )
    assert response.status_code == 404


async def test_delete_nonexistent_risk_returns_404(client: AsyncClient) -> None:
    response = await client.delete("/risks/64b64b64b64b64b64b64b64b")
    assert response.status_code == 404


async def test_delete_invalid_object_id_returns_400(client: AsyncClient) -> None:
    response = await client.delete("/risks/garbage-id")
    assert response.status_code == 400


async def test_list_risks_filters_by_archetype_and_severity(
    client: AsyncClient, valid_risk_payload: dict
) -> None:
    rag_payload = dict(
        valid_risk_payload,
        title="RAG Retrieval Poisoning Risk",
        archetype="RAG",
        severity="High",
        category="Retrieval Poisoning",
    )
    await client.post("/risks", json=valid_risk_payload)  # Agentic / Critical
    await client.post("/risks", json=rag_payload)  # RAG / High

    agentic_response = await client.get("/risks", params={"archetype": "Agentic"})
    assert agentic_response.status_code == 200
    assert all(r["archetype"] == "Agentic" for r in agentic_response.json())

    rag_high_response = await client.get(
        "/risks", params={"archetype": "RAG", "severity": "High"}
    )
    assert rag_high_response.status_code == 200
    titles = [r["title"] for r in rag_high_response.json()]
    assert "RAG Retrieval Poisoning Risk" in titles


async def test_search_alias_matches_list_filters(
    client: AsyncClient, valid_risk_payload: dict
) -> None:
    await client.post("/risks", json=valid_risk_payload)

    list_response = await client.get("/risks", params={"archetype": "Agentic"})
    search_response = await client.get("/risks/search", params={"archetype": "Agentic"})

    assert list_response.status_code == search_response.status_code == 200
    assert list_response.json() == search_response.json()


async def test_health_check(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert "status" in body
    assert "mongo_connected" in body
