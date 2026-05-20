# CLAUDE.md

# Maintainer's Copilot

Production-shaped AI assistant for open-source maintainers.

The system helps maintainers:
- classify GitHub issues;
- summarize issue threads;
- extract technical entities;
- search documentation and resolved issues using advanced RAG;
- draft grounded maintainer responses;
- store explicit long-term memory;
- manage embeddable support widgets.

Main stack:
- FastAPI
- PostgreSQL + pgvector
- Redis
- MinIO
- Vault
- Streamlit
- React widget
- Docker Compose

Architecture style:
- clean architecture;
- async-first backend;
- tool-calling LLM;
- hybrid RAG;
- production-shaped engineering practices.

---

# Critical Architecture Rules

## Separation of Responsibilities

- Routes handle HTTP only.
- Services own business logic.
- Repositories own SQL/database access only.
- Domain models are separate from ORM models.
- Infrastructure adapters wrap external systems.
- Prompts live inside `prompts/`.
- Tools live inside `tools/`.

Never mix responsibilities inside giant files.

---

## Async Rules

Use async end-to-end:
- async FastAPI routes;
- async SQLAlchemy sessions;
- `httpx.AsyncClient`;
- async LLM SDK methods when available.

Avoid:
- `requests`
- `time.sleep`
- blocking I/O inside request paths

CPU-heavy work should use workers or `asyncio.to_thread`.

---

## Dependency Injection

Use FastAPI `Depends()` for:
- DB sessions
- authenticated users
- services
- settings
- Redis
- MinIO
- Vault
- LLM clients
- model-server clients

Do not construct dependencies directly inside routes.

---

## Lifespan Singletons

Load expensive shared resources once in lifespan:
- DB engine
- Redis client
- HTTP client
- embedding models
- LLM clients
- tracing clients
- model-server clients

Reuse them through dependencies.

---

## Configuration Rules

Use `pydantic-settings`.

Rules:
- no `os.getenv()` outside config;
- typed settings only;
- use `extra="forbid"`;
- `.env.example` documents all variables.

Secrets come from Vault, not hardcoded values.

---

## API and DTO Rules

Use Pydantic models for:
- request bodies;
- response models;
- tool schemas;
- webhook payloads;
- structured errors.

Never return raw ORM models directly.

---

## Logging Rules

Use structured JSON logging.

Include:
- timestamp
- level
- service
- request_id
- trace_id
- event name

Do not use `print()` in application code.

---

## Error Handling Rules

Use structured domain exceptions:
- `NotFoundError`
- `PermissionDeniedError`
- `ValidationDomainError`
- `ToolFailureError`
- `ExternalServiceError`
- `ModelUnavailableError`

Map exceptions centrally to HTTP responses.

Never expose stack traces to users.

---

## Tool Rules

Every tool must have:
- clear name;
- docstring;
- typed Pydantic args schema;
- typed output schema;
- structured error handling.

Tool failures should not crash the chatbot.

---

# RAG Rules

Use hybrid retrieval:
- dense vector retrieval;
- sparse/BM25 retrieval;
- score fusion;
- reranking.

Avoid naive fixed-size chunking as the final approach.

Preferred chunking:
- markdown-aware for docs;
- issue-aware for GitHub issues.

Always store metadata with chunks.

Before retrieval:
- rewrite vague queries;
- use extracted entities;
- use conversation context.

---

# Memory Rules

Short-term memory:
- Redis;
- TTL-based;
- recent conversation context only.

Long-term memory:
- Postgres + pgvector;
- semantic memory only for MVP.

Rules:
- no automatic long-term memory writes;
- memory writes require explicit `write_memory` tool;
- every write creates audit log;
- redact before storing.

---

# Security Rules

Secrets must come from Vault:
- JWT signing keys;
- DB credentials;
- MinIO credentials;
- API keys;
- tracing keys.

Redact sensitive data before:
- logs;
- traces;
- memory writes;
- snapshots;
- error responses.

Widget security:
- origin allowlisting;
- CSP/frame-ancestors restrictions;
- runtime widget validation.

---

# Authentication Rules

Use JWT auth with `fastapi-users`.

Rules:
- 401 = unauthenticated;
- 403 = authenticated but forbidden;
- protected routes require explicit dependencies.

Roles:
- maintainer
- admin

---

# Evaluation Rules

CI must run:
- linting;
- type-checking;
- unit tests;
- redaction tests;
- classification evals;
- RAG evals;
- smoke tests.

Eval thresholds must never be disabled or set to zero.

Prevent:
- train/test leakage;
- retrieval leakage;
- prompt leakage.

---

# Frontend Rules

Streamlit:
- internal/admin dashboard only;
- chat;
- memory inspection;
- widget configuration;
- eval viewing.

React widget:
- embeddable production-like UI;
- runtime config;
- origin allowlisting;
- small bundle size;
- postMessage resizing.

---

# Docker Rules

Be able to explain:
- every service;
- every volume;
- every network;
- every healthcheck.

Remember:
- networks = communication;
- volumes = persistence.

Do not hardcode environment-specific URLs.

---

# Testing Rules

Minimum tests:
- schema validation tests;
- auth tests;
- permission tests;
- redaction tests;
- tool tests;
- one end-to-end chat flow;
- RAG eval script;
- classification eval script.

Tests must run in CI.

---

# Key Project Decisions

- Single-agent tool-calling architecture.
- Separate API service and model server.
- Hybrid RAG instead of dense-only retrieval.
- Explicit memory writes only.
- Async-first backend.
- Structured observability required.
- Production-shaped architecture preferred over shortcuts.

---

# Folder Responsibilities

apps/api/app/api/routes
- HTTP layer only

apps/api/app/services
- business logic

apps/api/app/repositories
- database access

apps/api/app/domain
- domain models and domain types

apps/api/app/tools
- LLM tool wrappers

apps/api/app/prompts
- prompt templates only

apps/api/app/infra
- external systems and infrastructure adapters

apps/model_server
- ML/NLP inference services

apps/streamlit_app
- internal/admin UI

apps/widget
- embeddable React widget

---

# References

See:
- `PLAN.md` for full implementation roadmap
- `ENGINEERING_RULES.md` for engineering standards
- `ARCH.md` for architecture explanations
- `DECISIONS.md` for defended technical decisions
- `EVALS.md` for evaluation methodology
- `SECURITY.md` for security design
- `RUNBOOK.md` for operational/debugging instructions