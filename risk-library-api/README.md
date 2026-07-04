# Risk Library API

A reference/demo FastAPI service for cataloging AI system risks — the kind of
risks that show up in RAG pipelines, agentic systems, fine-tuned models, and
classical ML deployments. Built as a production-quality example: async
Mongo access throughout, strict Pydantic v2 validation, consistent
structured error responses, and a real test suite.

## Overview & architecture

```
risk-library-api/
├── app/
│   ├── main.py          # FastAPI app: routers, exception handlers, startup/shutdown
│   ├── config.py         # Environment-driven settings (Mongo URI, DB name, port, CORS)
│   ├── database.py       # Motor client lifecycle: connect/disconnect/ping
│   ├── models.py          # Pydantic v2 schemas + enums (RiskCreate/Update/Response)
│   ├── crud.py             # Async DB access functions, isolated from route handlers
│   ├── routers/risks.py    # /risks route handlers (thin — delegate to crud.py)
│   └── seed_data.py        # Idempotent seed script (3 RAG + 3 Agentic risks)
├── tests/test_risks.py     # pytest + httpx tests: CRUD lifecycle, validation, errors
├── requirements.txt
├── docker-compose.yml       # Local MongoDB
├── .env.example
└── README.md
```

**Request flow:** `routers/risks.py` parses/validates path & query params (and
raises 400/404 `HTTPException`s directly for id/not-found problems) →
delegates to `crud.py` for the actual Motor calls → Pydantic models in
`models.py` validate the request body and shape the response. Three global
exception handlers in `main.py` guarantee every error response — whether it's
a Pydantic validation failure, an `HTTPException`, or an unexpected crash —
comes back in the same `{"error": ..., "detail": ...}` envelope.

**Why Motor, not PyMongo:** FastAPI request handlers run on an event loop;
PyMongo is a blocking driver and would stall that loop under load. Motor
(the official async MongoDB driver) is used end-to-end so no request handler
ever blocks on I/O.

## Setup

### 1. Create a virtual environment and install dependencies

```bash
python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS/Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure environment variables

```bash
cp .env.example .env
```

The defaults in `.env.example` work out of the box with the bundled
`docker-compose.yml` — you only need to edit `.env` if you're pointing at a
different Mongo instance, database name, or port.

| Variable | Default | Purpose |
|---|---|---|
| `MONGO_URI` | `mongodb://localhost:27017` | MongoDB connection string |
| `MONGO_DB_NAME` | `risk_library` | Database name |
| `MONGO_COLLECTION` | `risks` | Collection name |
| `APP_HOST` | `0.0.0.0` | Uvicorn bind host |
| `APP_PORT` | `8000` | Uvicorn bind port |
| `CORS_ORIGINS` | `*` | Comma-separated allowed origins (see note below) |
| `MONGO_SERVER_SELECTION_TIMEOUT_MS` | `5000` | Max time to wait for Mongo before failing fast on startup |

**CORS note:** CORS middleware is enabled in `main.py` via
`CORSMiddleware`, configured from `CORS_ORIGINS`. It defaults to `*` for
local development/demo convenience — set `CORS_ORIGINS` to an explicit
comma-separated origin list before deploying anywhere real.

### 3. Start MongoDB

```bash
docker-compose up -d
```

This starts a local `mongo:7` container on port 27017 with a persistent
named volume.

### 4. Seed the database

```bash
python -m app.seed_data
```

Inserts (or updates, if re-run) exactly 6 risks: 3 with `archetype=RAG` and
3 with `archetype=Agentic`. The script upserts on `title`, so running it
multiple times updates the same 6 documents in place instead of creating
duplicates.

### 5. Run the server

```bash
uvicorn app.main:app --reload
```

The API is now at `http://localhost:8000`. Interactive docs (Swagger UI) are
at `http://localhost:8000/docs`.

### One-liner (after cloning, with Mongo already available)

```bash
docker-compose up -d && pip install -r requirements.txt && python -m app.seed_data && uvicorn app.main:app --reload
```

## Data model

A `Risk` has the following fields:

| Field | Type | Notes |
|---|---|---|
| `id` | `str` | Mongo ObjectId, always serialized as a plain string |
| `title` | `str` | Required, 3–200 chars, non-blank after stripping whitespace |
| `description` | `str` | Required, min 10 chars |
| `archetype` | enum | `RAG`, `Agentic`, `Fine-tuned`, `Multi-agent`, `Classical ML` |
| `severity` | enum | `Low`, `Medium`, `High`, `Critical` |
| `likelihood` | enum | `Low`, `Medium`, `High` |
| `category` | `str` | Required, e.g. `Hallucination`, `Data Privacy`, `Tool Misuse`, `Prompt Injection`, `Retrieval Poisoning` |
| `mitigation` | `str` | Required, min 10 chars — recommended mitigation strategy |
| `owner` | `str \| null` | Optional |
| `tags` | `list[str]` | Optional, defaults to `[]` |
| `created_at` | `datetime` | Server-set, immutable after creation |
| `updated_at` | `datetime` | Server-set, refreshed on every write |

`id`, `created_at`, and `updated_at` are never accepted from the client —
they're set by the server and rejected/ignored if present in a request body
(the `RiskCreate`/`RiskUpdate` schemas simply don't define those fields).

## Endpoint documentation

All responses use these schemas:
- **RiskCreate** (request body for POST): `title`, `description`, `archetype`, `severity`, `likelihood`, `category`, `mitigation`, `owner?`, `tags?`
- **RiskUpdate** (request body for PATCH): all of the above, all optional
- **RiskResponse** (response body): `RiskCreate` fields + `id`, `created_at`, `updated_at`
- **Error envelope** (all error responses): `{"error": "<message or summary>", "detail": <null | string | structured list>}`

---

### `POST /risks`

Create a new risk.

- **Request body:** `RiskCreate`
- **Response:** `201 Created` → `RiskResponse`
- **Errors:**
  - `400` — validation failure (missing/blank/too-short field, invalid enum value)
  - `500` — unexpected server/DB error

### `GET /risks`

List risks, optionally filtered.

- **Query params:** `archetype` (optional enum), `severity` (optional enum)
- **Response:** `200 OK` → `list[RiskResponse]`
- **Errors:**
  - `400` — invalid value passed for `archetype`/`severity` (not one of the enum values)
  - `500` — unexpected server/DB error

### `GET /risks/search`

Explicit alias for `GET /risks` with the same `archetype`/`severity` query
params and identical behavior — provided for readability when the intent is
specifically "search".

### `GET /risks/{risk_id}`

Fetch a single risk by id.

- **Path param:** `risk_id` — a MongoDB ObjectId string
- **Response:** `200 OK` → `RiskResponse`
- **Errors:**
  - `400` — `risk_id` is not a syntactically valid ObjectId
  - `404` — `risk_id` is well-formed but no matching risk exists
  - `500` — unexpected server/DB error

### `PATCH /risks/{risk_id}`

Partially update a risk — only the fields present in the request body are
changed; everything else is left untouched. `updated_at` is always refreshed.

- **Path param:** `risk_id`
- **Request body:** `RiskUpdate` (must contain at least one field)
- **Response:** `200 OK` → `RiskResponse`
- **Errors:**
  - `400` — `risk_id` is not a valid ObjectId, OR the request body is empty/has no recognized fields, OR a provided field fails validation
  - `404` — `risk_id` is well-formed but no matching risk exists
  - `500` — unexpected server/DB error

### `DELETE /risks/{risk_id}`

Delete a risk.

- **Path param:** `risk_id`
- **Response:** `200 OK` → `{"id": "<risk_id>", "deleted": true}`
- **Errors:**
  - `400` — `risk_id` is not a valid ObjectId
  - `404` — `risk_id` is well-formed but no matching risk exists
  - `500` — unexpected server/DB error

### `GET /health`

Health check that also pings the live MongoDB connection.

- **Response:** `200 OK` → `{"status": "ok" | "degraded", "mongo_connected": true | false}`

---

## Error handling summary

| Situation | Status | Body shape |
|---|---|---|
| Pydantic/request validation failure (bad body or query param) | `400` | `{"error": "Validation failed", "detail": [{"field": ..., "message": ..., "type": ...}, ...]}` |
| Malformed ObjectId in a path param | `400` | `{"error": "'<id>' is not a valid risk id.", "detail": null}` |
| Empty PATCH body | `400` | `{"error": "Update body must contain at least one field to update.", "detail": null}` |
| Risk not found | `404` | `{"error": "Risk with id '<id>' was not found.", "detail": null}` |
| Unhandled server/DB error | `500` | `{"error": "Internal server error", "detail": "An unexpected error occurred."}` |

Unexpected exceptions are logged server-side with a full stack trace but
**never** exposed to the client — the response body is always the generic
message above.

MongoDB connection failures are handled explicitly on startup: `connect_to_mongo()`
issues a `ping` command against the configured URI, and if that fails the
app raises immediately with a clear log message instead of starting in a
broken state and hanging on the first request.

## Sample curl commands

Create a risk (`201`):

```bash
curl -X POST http://localhost:8000/risks \
  -H "Content-Type: application/json" \
  -d '{
        "title": "Uncontrolled Tool Invocation",
        "description": "An agent invokes tools beyond the scope the user intended.",
        "archetype": "Agentic",
        "severity": "Critical",
        "likelihood": "Medium",
        "category": "Tool Misuse",
        "mitigation": "Require human-in-the-loop confirmation for high-impact tool calls.",
        "owner": "Agent Platform Team",
        "tags": ["tool-use", "autonomy"]
      }'
```

List all risks (`200`):

```bash
curl http://localhost:8000/risks
```

List risks filtered by archetype and severity (`200`):

```bash
curl "http://localhost:8000/risks?archetype=RAG&severity=High"
```

Search alias, same filters (`200`):

```bash
curl "http://localhost:8000/risks/search?archetype=Agentic"
```

Get one risk by id (`200`) — replace `<risk_id>` with a real id from a create/list response:

```bash
curl http://localhost:8000/risks/<risk_id>
```

Partially update a risk (`200`):

```bash
curl -X PATCH http://localhost:8000/risks/<risk_id> \
  -H "Content-Type: application/json" \
  -d '{"severity": "High", "owner": "Platform Security"}'
```

Delete a risk (`200`):

```bash
curl -X DELETE http://localhost:8000/risks/<risk_id>
```

Health check:

```bash
curl http://localhost:8000/health
```

**Validation failure example (`400`)** — title too short and mitigation too short:

```bash
curl -X POST http://localhost:8000/risks \
  -H "Content-Type: application/json" \
  -d '{
        "title": "ab",
        "description": "Too short a description won't pass either? this one is fine.",
        "archetype": "RAG",
        "severity": "Low",
        "likelihood": "Low",
        "category": "Hallucination",
        "mitigation": "short"
      }'
```

Response:

```json
{
  "error": "Validation failed",
  "detail": [
    {"field": "title", "message": "String should have at least 3 characters", "type": "string_too_short"},
    {"field": "mitigation", "message": "String should have at least 10 characters", "type": "string_too_short"}
  ]
}
```

**Not-found example (`404`)** — well-formed but nonexistent id:

```bash
curl http://localhost:8000/risks/64b64b64b64b64b64b64b64b
```

Response:

```json
{"error": "Risk with id '64b64b64b64b64b64b64b64b' was not found.", "detail": null}
```

**Malformed id example (`400`)**:

```bash
curl http://localhost:8000/risks/not-an-object-id
```

Response:

```json
{"error": "'not-an-object-id' is not a valid risk id.", "detail": null}
```

## Running tests

```bash
pip install -r requirements.txt
pytest
```

Tests exercise the real FastAPI app and route/validation/error-handling logic
over HTTP via `httpx.AsyncClient`, but substitute an in-memory
`mongomock-motor` collection for the live Mongo connection (via FastAPI's
`dependency_overrides`) so the suite runs hermetically without requiring
`docker-compose up`. Coverage includes: full create → get → update → delete
→ verify-404-after-delete lifecycle, field-level validation failures (400),
malformed ObjectId handling (400), not-found handling (404), empty-PATCH-body
rejection (400), archetype/severity filtering, the `/risks/search` alias, and
the health check.
