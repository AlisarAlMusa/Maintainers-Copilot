# Architecture

## Service Shape

The compose stack follows the brief:

- `api`: main FastAPI app for auth, chat, memory, RAG orchestration, widget configuration, and model-server calls.
- `model-server`: dedicated FastAPI inference service for classifier, NER, and summarizer.
- `chatbot`: Streamlit internal surface for authenticated users/admins.
- `widget`: static server for the built React widget and loader.
- `host`: demo host app that embeds the widget.
- `migrate`: runs Alembic migrations and exits.
- `db`: Postgres 16 with pgvector.
- `postgres-init`: one-shot bootstrap for the separate MLflow metadata database.
- `redis`: short-term memory and cache.
- `minio`: blob storage for model artifacts, eval reports, plots, and retrieved chunk snapshots.
- `minio-init`: one-shot bucket bootstrap for MLflow artifacts.
- `mlflow`: tracking server for training metrics, model registry metadata, and proxied artifact access.
- `vault`: development Vault for all secrets.
- `jaeger`: local tracing UI.

## Backend Layers

Both FastAPI services keep the same separation:

- `api/`: HTTP only. Routers do not touch SQLAlchemy, Redis, MinIO, Azure SDKs, or model internals.
- `services/`: business logic, tool orchestration, transactions, memory/cache policy.
- `repositories/`: SQL/data access only.
- `domain/`: Pydantic request, response, and domain models distinct from ORM models.
- `infra/`: adapters for settings, Vault, tracing, logging, redaction, external clients, and service-to-service HTTP.

## Standards Applied

- Async I/O by default; blocking ML work runs through `asyncio.to_thread` or a controlled executor.
- FastAPI dependency injection provides settings, clients, services, sessions, and current users.
- Lifespan initializes shared resources once and disposes them at shutdown.
- Typed settings are centralized; app code does not call `os.getenv` directly.
- Pydantic validates every HTTP, tool, and external boundary.
- External calls use timeouts, bounded retries, and explicit fallback behavior.
- Structured logs include request ID and trace ID after redaction.
- Ruff, mypy, pytest, and compose validation run in CI.

## Data Flow

1. Dataset scripts fetch closed pandas issues and comments.
2. Label mapping converts maintainer labels to `bug`, `feature`, `docs`, or `question`.
3. Split logic preserves class balance and keeps the test split newer than train.
4. Colab logs training metrics and artifacts to MLflow; MLflow stores metadata in Postgres and artifacts in MinIO.
5. `model-server` loads classifier/NER/summarizer artifacts at startup.
6. `api` wraps model-server endpoints as chatbot tools.
7. RAG retrieves from Postgres pgvector and stores audit/eval artifacts in MinIO.
8. Chat state uses Redis for short-term memory and Postgres pgvector for long-term memory.
