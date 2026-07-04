"""Standalone, idempotent seed script for the Risk Library.

Usage:
    python -m app.seed_data

Upserts a fixed set of 6 realistic risks (3 archetype=RAG, 3 archetype=Agentic)
keyed on title, so it is safe to run repeatedly — re-running updates the
existing documents in place rather than creating duplicates.
"""
from __future__ import annotations

import asyncio
import logging

from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import PyMongoError

from app.config import settings
from app.models import Likelihood, RiskArchetype, RiskCreate, Severity, utcnow

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("risk_library.seed")


SEED_RISKS: list[RiskCreate] = [
    # --- RAG (3) ---
    RiskCreate(
        title="Retrieval of Stale or Poisoned Documents",
        description=(
            "The retrieval layer surfaces outdated, deprecated, or maliciously "
            "injected documents from the knowledge base, causing the model to "
            "ground its answer in incorrect or adversarial content."
        ),
        archetype=RiskArchetype.RAG,
        severity=Severity.HIGH,
        likelihood=Likelihood.MEDIUM,
        category="Retrieval Poisoning",
        mitigation=(
            "Enforce document freshness TTLs, content provenance checks, and "
            "signed/allow-listed ingestion pipelines. Periodically re-index and "
            "purge stale content, and run anomaly detection on newly ingested "
            "documents before they become retrievable."
        ),
        owner="Data Platform Team",
        tags=["retrieval", "data-poisoning", "knowledge-base"],
    ),
    RiskCreate(
        title="Embedding-Based Data Leakage",
        description=(
            "Sensitive or PII-laden source documents are embedded and stored in "
            "the vector index; embeddings can be partially inverted or similarity "
            "search can surface confidential content to unauthorized users."
        ),
        archetype=RiskArchetype.RAG,
        severity=Severity.CRITICAL,
        likelihood=Likelihood.LOW,
        category="Data Privacy",
        mitigation=(
            "Apply PII scrubbing/redaction before embedding, enforce per-tenant "
            "vector namespace isolation with row-level access control, and audit "
            "retrieval queries for cross-tenant or over-privileged access."
        ),
        owner="Security Team",
        tags=["embeddings", "pii", "vector-store", "data-leakage"],
    ),
    RiskCreate(
        title="Hallucination from Irrelevant Retrieved Context",
        description=(
            "When the retriever returns low-relevance or no matching chunks, the "
            "model fabricates an answer instead of acknowledging insufficient "
            "context, presenting confident but ungrounded claims to the user."
        ),
        archetype=RiskArchetype.RAG,
        severity=Severity.MEDIUM,
        likelihood=Likelihood.HIGH,
        category="Hallucination",
        mitigation=(
            "Set a minimum relevance-score threshold before context is passed to "
            "the model, add an explicit 'insufficient context' fallback response, "
            "and evaluate groundedness with citation-checking on generated answers."
        ),
        owner="ML Platform Team",
        tags=["hallucination", "retrieval-quality", "grounding"],
    ),
    # --- Agentic (3) ---
    RiskCreate(
        title="Uncontrolled Tool Invocation",
        description=(
            "An autonomous agent invokes tools (e.g. shell commands, external "
            "APIs, payment actions) beyond the scope the user intended, due to "
            "ambiguous instructions or prompt injection from tool output."
        ),
        archetype=RiskArchetype.AGENTIC,
        severity=Severity.CRITICAL,
        likelihood=Likelihood.MEDIUM,
        category="Tool Misuse",
        mitigation=(
            "Require explicit allow-listing of callable tools per task, enforce "
            "human-in-the-loop confirmation for high-impact actions, and sandbox "
            "tool execution with strict input/output schema validation."
        ),
        owner="Agent Platform Team",
        tags=["tool-use", "autonomy", "prompt-injection"],
    ),
    RiskCreate(
        title="Goal Drift Over Multi-Step Execution",
        description=(
            "During long-horizon, multi-step task execution, the agent's "
            "intermediate reasoning gradually diverges from the user's original "
            "goal, compounding small misinterpretations into a significantly off-"
            "target final outcome."
        ),
        archetype=RiskArchetype.AGENTIC,
        severity=Severity.MEDIUM,
        likelihood=Likelihood.HIGH,
        category="Goal Misalignment",
        mitigation=(
            "Re-anchor the agent to the original goal at fixed checkpoints, cap "
            "the number of autonomous steps before requiring user confirmation, "
            "and log/replay intermediate reasoning traces for auditability."
        ),
        owner="ML Platform Team",
        tags=["multi-step", "goal-drift", "planning"],
    ),
    RiskCreate(
        title="Privilege Escalation via Chained Tool Calls",
        description=(
            "An agent combines multiple individually low-privilege tool calls "
            "(e.g. read config, then write file, then trigger deploy) in a "
            "sequence that achieves an effective privilege level none of the "
            "individual tools were meant to grant on their own."
        ),
        archetype=RiskArchetype.AGENTIC,
        severity=Severity.HIGH,
        likelihood=Likelihood.LOW,
        category="Privilege Escalation",
        mitigation=(
            "Apply least-privilege scoping per tool call rather than per session, "
            "monitor for suspicious tool-call sequences, and require step-up "
            "authorization when a chain of actions crosses a privilege boundary."
        ),
        owner="Security Team",
        tags=["privilege-escalation", "tool-chaining", "agent-security"],
    ),
]


async def seed() -> None:
    client: AsyncIOMotorClient = AsyncIOMotorClient(
        settings.mongo_uri,
        serverSelectionTimeoutMS=settings.mongo_server_selection_timeout_ms,
    )
    try:
        await client.admin.command("ping")
    except PyMongoError as exc:
        logger.error("Could not connect to MongoDB at '%s': %s", settings.mongo_uri, exc)
        client.close()
        raise SystemExit(1) from exc

    collection = client[settings.mongo_db_name][settings.mongo_collection]

    inserted, updated = 0, 0
    now = utcnow()

    for risk in SEED_RISKS:
        document = risk.model_dump()
        result = await collection.update_one(
            {"title": document["title"]},
            {
                "$set": {**document, "updated_at": now},
                "$setOnInsert": {"created_at": now},
            },
            upsert=True,
        )
        if result.upserted_id is not None:
            inserted += 1
        else:
            updated += 1

    total = await collection.count_documents({})
    rag_count = await collection.count_documents({"archetype": RiskArchetype.RAG.value})
    agentic_count = await collection.count_documents({"archetype": RiskArchetype.AGENTIC.value})

    logger.info("Seed complete: %d inserted, %d updated (upserted on title).", inserted, updated)
    logger.info(
        "Collection '%s' now has %d total documents (%d RAG, %d Agentic among seeded titles).",
        settings.mongo_collection,
        total,
        rag_count,
        agentic_count,
    )
    for risk in SEED_RISKS:
        logger.info("  - [%s] %s (%s / %s)", risk.archetype, risk.title, risk.severity, risk.likelihood)

    client.close()


def main() -> None:
    asyncio.run(seed())


if __name__ == "__main__":
    main()
