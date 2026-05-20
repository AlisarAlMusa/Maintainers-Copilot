# PLAN.md — Maintainer's Copilot

## 1. Project Goal

Build a production-shaped Maintainer's Copilot: an authenticated AI assistant that helps open-source maintainers triage GitHub issues.

The system should:
- classify issues into `bug`, `feature`, `docs`, or `question`;
- compare three classification approaches on the same split, write desicions in DESICION.md;
- extract technical entities from issue text;
- summarize long issue threads;
- answer maintainer questions using advanced RAG over project docs and resolved issues;
- support short-term and long-term memory;
- expose two frontends: Streamlit for internal/admin use and a lightweight React widget for embedding;
- run golden evaluations in CI so quality regressions block merges;
- use clean architecture, Vault secrets, MinIO artifacts, Postgres persistence, tracing, redacted logs, and structured errors.

## 2. Core Product Story

A maintainer is reviewing many GitHub issues. Instead of manually reading, tagging, searching old issues, and drafting replies, they use the Maintainer's Copilot.

Example maintainer questions:
- "Classify this issue."
- "Summarize this thread."
- "What technical entities are mentioned?"
- "Have we seen this problem before?"
- "What docs explain this?"
- "Draft a maintainer-style answer."
- "Remember that for this repo, Python 3.12 upload crashes usually come from Starlette compatibility."

The assistant does not replace the maintainer. It helps them triage faster and with more evidence.

## 3. Main Users and Roles

### 3.1 Maintainer

A logged-in person who uses the copilot to:
- chat with the assistant;
- classify issues;
- summarize threads;
- search docs/resolved issues;
- view retrieved evidence;
- write explicit memories.

### 3.2 Admin

A privileged maintainer who can also:
- invite or manage maintainer accounts;
- configure embeddable widgets;
- inspect memory writes;
- inspect conversations/traces;
- review audit logs.

### 3.3 Public Website Visitor / Host App User

Optional/public surface. This person interacts with the embedded widget in a host app. The widget still calls the same backend, but has limited tools based on widget configuration.

## 4. Major Components

### 4.1 FastAPI API Service

Main backend for:
- authentication;
- authorization;
- chat orchestration;
- tool calling;
- memory;
- RAG;
- widget configuration;
- audit logs;
- eval reports metadata;
- serving widget loader script if needed.

### 4.2 Model Server

Separate FastAPI inference service for:
- issue classification;
- NER extraction;
- summarization.

Reason: ML/NLP inference is a separate concern from auth/chat/business logic. It also keeps the API service cleaner.

### 4.3 RAG Pipeline

Responsible for:
- loading docs and resolved issues;
- cleaning;
- smart chunking;
- embedding;
- sparse indexing;
- dense vector search;
- hybrid scoring;
- reranking;
- query rewriting;
- metadata filtering;
- retrieval evaluation.

### 4.4 Chatbot / Tool-Calling LLM

A single LLM that can call tools:
- `classify_issue`;
- `extract_entities`;
- `summarize_issue`;
- `rag_search`;
- `write_memory`.

This should not be a multi-agent system. One LLM chooses tools.

### 4.5 Streamlit Admin/Internal App

Internal dashboard for maintainers/admins:
- login;
- full chat UI;
- memory inspector;
- widget config page;
- generated embed snippets;
- conversation history;
- eval report viewer;
- trace links;
- audit log viewer.

### 4.6 React Widget

Small embeddable chat UI:
- collapsed bubble;
- expandable chat panel;
- streamed messages;
- runtime theme from widget config;
- iframe resize through `postMessage`;
- served as a static bundle;
- embedded by host apps through a loader script.

### 4.7 Host Demo App

Tiny static app that embeds the widget. Used in demo to show:
- allowed origin works;
- blocked origin fails through CSP/frame-ancestor restrictions.

### 4.8 Postgres + pgvector

Stores:
- users;
- roles;
- conversations;
- chat messages;
- long-term memory rows;
- memory embeddings;
- document chunks;
- chunk embeddings;
- widget configs;
- audit logs;
- eval report metadata;
- retrieval snapshots.

### 4.9 Redis

Stores:
- short-term conversation state;
- TTL chat context;
- temporary cache entries;
- possible streaming/session state.

### 4.10 MinIO

Stores:
- model artifacts or manifests;
- model cards;
- training plots;
- eval reports from CI;
- retrieved-chunk snapshots for recent conversations.

### 4.11 Vault

Stores secrets:
- JWT signing key;
- database password;
- MinIO credentials;
- LLM API key;
- tracing backend key;
- model-server service token if used.

The API should refuse to boot if Vault is unreachable.

### 4.12 Tracing Backend

Use LangSmith, OpenTelemetry + Jaeger, or another tracing backend.

Every conversation should produce a trace tree:
- user message;
- tool decision;
- classifier call;
- NER call;
- summarizer call;
- query rewrite;
- sparse retrieval;
- dense retrieval;
- rerank;
- final LLM generation.

## 5. Repository Structure

Recommended monorepo:

```text
maintainers-copilot/
  README.md
  PLAN.md
  ARCH.md
  DECISIONS.md
  RUNBOOK.md
  EVALS.md
  SECURITY.md
  ENGINEERING_RULES.md
  .env.example
  docker-compose.yml
  pyproject.toml
  uv.lock
  .pre-commit-config.yaml
  .github/
    workflows/
      ci.yml

  apps/
    api/
      Dockerfile
      app/
        main.py
        lifespan.py
        config.py
        dependencies.py

        api/
          routes/
            health.py
            auth.py
            users.py
            chat.py
            conversations.py
            memory.py
            rag.py
            widgets.py
            admin.py
            evals.py
          exception_handlers.py

        domain/
          auth.py
          users.py
          chat.py
          issues.py
          rag.py
          memory.py
          widgets.py
          evals.py
          errors.py

        services/
          auth_service.py
          user_service.py
          chat_service.py
          tool_orchestrator.py
          rag_service.py
          memory_service.py
          widget_service.py
          audit_service.py
          eval_service.py
          redaction_service.py
          conversation_service.py

        repositories/
          user_repository.py
          conversation_repository.py
          message_repository.py
          memory_repository.py
          chunk_repository.py
          widget_repository.py
          audit_repository.py
          eval_report_repository.py

        infra/
          db/
            base.py
            session.py
            models.py
          vault/
            client.py
          redis/
            client.py
          minio/
            client.py
          llm/
            client.py
          model_server/
            client.py
          tracing/
            tracing.py
          redaction/
            patterns.py
            redactor.py
          security/
            jwt.py
            permissions.py

        prompts/
          system_prompt.md
          bug_triage_prompt.md
          feature_triage_prompt.md
          docs_triage_prompt.md
          question_answer_prompt.md
          rag_answer_prompt.md
          query_rewrite_prompt.md
          memory_write_prompt.md

        tools/
          classify_issue.py
          extract_entities.py
          summarize_issue.py
          rag_search.py
          write_memory.py

        tests/
          test_auth.py
          test_permissions.py
          test_schemas.py
          test_redaction.py
          test_tools.py
          test_rag_service.py
          test_chat_e2e.py
          test_widget_security.py

      alembic/
        env.py
        versions/

    model_server/
      Dockerfile
      app/
        main.py
        lifespan.py
        config.py
        dependencies.py
        api/
          routes/
            health.py
            classify.py
            ner.py
            summarize.py
        services/
          classification_service.py
          ner_service.py
          summarization_service.py
          model_registry_service.py
        domain/
          classification.py
          ner.py
          summarization.py
        infra/
          model_loader.py
          redaction.py
        tests/
          test_classify_contract.py
          test_ner_contract.py
          test_summarize_contract.py

    streamlit_app/
      Dockerfile
      app.py
      pages/
        Chat.py
        Memory_Inspector.py
        Widget_Config.py
        Eval_Reports.py
        Audit_Logs.py
      services/
        api_client.py
        auth_client.py

    widget/
      Dockerfile
      package.json
      vite.config.ts
      src/
        main.tsx
        App.tsx
        api/
          client.ts
        components/
          ChatBubble.tsx
          ChatPanel.tsx
          MessageList.tsx
          MessageInput.tsx
        styles/
          widget.css
      public/
        widget-loader.js

    host/
      Dockerfile
      index.html
      blocked.html

  data/
    raw/
    processed/
    golden/
      classification_golden.jsonl
      rag_golden.jsonl

  scripts/
    fetch_issues.py
    build_dataset.py
    train_classical.py
    train_transformer.py
    run_llm_baseline.py
    ingest_rag_corpus.py
    run_classification_eval.py
    run_rag_eval.py
    upload_eval_report.py
```

## 6. Database Tables

### 6.1 Auth/User Tables

Use `fastapi-users` where possible.

Core tables:
- `users`
- `roles` or role field on users
- `invites`

### 6.2 Conversations

`conversations`
- `id`
- `owner_user_id`
- `title`
- `created_at`
- `updated_at`

`messages`
- `id`
- `conversation_id`
- `role`
- `content_redacted`
- `trace_id`
- `created_at`

### 6.3 Memory

`memories`
- `id`
- `owner_user_id`
- `memory_type` (`semantic`, `episodic`, or `procedural`)
- `content_redacted`
- `embedding`
- `source_conversation_id`
- `created_at`
- `deleted_at`

Recommended for first version: semantic memory.

### 6.4 RAG Corpus

`documents`
- `id`
- `source_type` (`docs`, `resolved_issue`)
- `source_url`
- `repo`
- `title`
- `metadata`
- `created_at`

`chunks`
- `id`
- `document_id`
- `chunk_text_redacted`
- `embedding`
- `sparse_terms` or external BM25 index reference
- `metadata`
- `created_at`

### 6.5 Widgets

`widgets`
- `id`
- `public_widget_id`
- `name`
- `allowed_origins`
- `theme`
- `greeting`
- `enabled_tools`
- `is_active`
- `created_by`
- `created_at`
- `updated_at`

### 6.6 Audit Logs

`audit_logs`
- `id`
- `actor_user_id`
- `action`
- `target_type`
- `target_id`
- `metadata_redacted`
- `created_at`

Audit events:
- user invited;
- role changed;
- memory written;
- memory deleted;
- widget created;
- widget updated;
- conversation deleted.

### 6.7 Eval Reports

`eval_reports`
- `id`
- `report_type`
- `commit_sha`
- `metrics`
- `minio_key`
- `passed`
- `created_at`

## 7. API Routes

### 7.1 Health and Readiness

```text
GET /health
GET /ready
```

Use:
- `/health`: process is alive.
- `/ready`: Vault reachable, DB reachable, Redis reachable, model server reachable, eval thresholds valid.

### 7.2 Auth Routes

If using `fastapi-users`, include generated routes:

```text
POST /auth/register
POST /auth/jwt/login
POST /auth/jwt/logout
GET  /users/me
PATCH /users/me
```

Custom admin routes:

```text
POST /admin/invites
GET  /admin/users
PATCH /admin/users/{user_id}/role
PATCH /admin/users/{user_id}/disable
```

Rules:
- Missing/bad token → 401.
- Valid token but insufficient role → 403.

### 7.3 Chat Routes

```text
POST /chat/messages
POST /chat/messages/stream
GET  /chat/conversations
POST /chat/conversations
GET  /chat/conversations/{conversation_id}
DELETE /chat/conversations/{conversation_id}
```

`POST /chat/messages` request:
```json
{
  "conversation_id": "optional",
  "message": "Summarize this issue and find related fixes.",
  "issue_text": "optional raw GitHub issue body",
  "widget_id": "optional"
}
```

Response:
```json
{
  "conversation_id": "...",
  "answer": "...",
  "tools_used": ["summarize_issue", "rag_search"],
  "retrieved_chunks": [...],
  "trace_id": "..."
}
```

### 7.4 Tool Routes / Direct Utility Routes

These can be used by the Streamlit app and by tests.

```text
POST /tools/classify
POST /tools/entities
POST /tools/summarize
POST /tools/rag-search
POST /tools/write-memory
```

The chatbot also calls these internally as tools.

### 7.5 RAG Routes

```text
POST /rag/query
POST /rag/ingest
GET  /rag/chunks/{chunk_id}
GET  /rag/documents
GET  /rag/documents/{document_id}
```

`POST /rag/ingest` should be admin-only.

### 7.6 Memory Routes

```text
GET    /memory
POST   /memory
DELETE /memory/{memory_id}
POST   /memory/search
```

Important rule:
- The LLM should not auto-write long-term memory.
- It must call an explicit `write_memory` tool.

### 7.7 Widget Routes

```text
POST   /admin/widgets
GET    /admin/widgets
GET    /admin/widgets/{widget_id}
PATCH  /admin/widgets/{widget_id}
DELETE /admin/widgets/{widget_id}

GET    /widgets/{public_widget_id}/config
POST   /widgets/{public_widget_id}/chat
GET    /widget.js
GET    /widget/app
```

Security:
- widget config includes allowed origins;
- CORS and CSP/frame-ancestors are derived from database config;
- widget is disabled if origin is not allowed.

### 7.8 Eval Routes

```text
GET  /admin/evals/reports
GET  /admin/evals/reports/{report_id}
POST /admin/evals/run/classification
POST /admin/evals/run/rag
```

Manual run routes are optional; CI scripts are required.

### 7.9 Audit Routes

```text
GET /admin/audit-logs
```

Admin-only.

## 8. Model Server Routes

```text
GET  /health
GET  /ready

POST /classify
POST /ner
POST /summarize
```

### 8.1 `/classify`

Request:
```json
{
  "issue_title": "Upload crashes on Python 3.12",
  "issue_body": "...",
  "model_name": "transformer"
}
```

Response:
```json
{
  "label": "bug",
  "confidence": 0.91,
  "model_name": "transformer",
  "latency_ms": 72
}
```

### 8.2 `/ner`

Request:
```json
{
  "text": "FastAPI crashes with JWTDecodeError on Python 3.12"
}
```

Response:
```json
{
  "entities": [
    {"text": "FastAPI", "type": "library"},
    {"text": "JWTDecodeError", "type": "error"},
    {"text": "Python 3.12", "type": "runtime_version"}
  ]
}
```

### 8.3 `/summarize`

Request:
```json
{
  "text": "long thread..."
}
```

Response:
```json
{
  "summary": "Users report upload crashes on Python 3.12...",
  "key_points": [...]
}
```

## 9. Services Per Component

### 9.1 API Services

#### `AuthService`
- register maintainer/admin;
- validate JWT;
- handle role checks.

#### `UserService`
- list maintainers;
- manage roles;
- disable accounts.

#### `ChatService`
- receives user/maintainer message;
- loads short-term context;
- calls tool orchestrator;
- stores messages;
- streams answer if requested.

#### `ToolOrchestrator`
- registers tools with LLM;
- validates tool inputs;
- catches tool failures;
- returns structured tool errors instead of crashing.

#### `RagService`
- query rewriting;
- metadata filtering;
- sparse retrieval;
- dense retrieval;
- score fusion;
- reranking;
- prompt context assembly;
- retrieved snapshot storage to MinIO.

#### `MemoryService`
- short-term memory in Redis;
- long-term memory in Postgres + pgvector;
- explicit memory writes;
- memory search;
- audit memory writes.

#### `WidgetService`
- create/update widget configs;
- validate allowed origins;
- generate embed snippets;
- serve runtime config.

#### `AuditService`
- write audit rows for sensitive actions.

#### `RedactionService`
- redact secrets before logs, traces, memory, and retrieved snapshots.

#### `EvalService`
- read eval report metadata;
- optionally trigger eval scripts;
- upload results to MinIO.

### 9.2 Model Server Services

#### `ClassificationService`
- load classical ML model;
- load fine-tuned transformer;
- call LLM baseline if needed;
- expose consistent prediction contract.

#### `NERService`
- extract technical entities using rules, spaCy, GLiNER, or LLM-assisted extraction;
- return typed entity list.

#### `SummarizationService`
- summarize issue/thread using pretrained summarizer or LLM;
- return compact summary and key points.

#### `ModelRegistryService`
- load model artifacts from local path/MinIO;
- verify SHA-256 hash against model card;
- refuse boot if expected weights are missing or invalid.

## 10. RAG Design

### 10.1 Corpus

The searchable corpus includes:
- project documentation;
- README and markdown docs;
- resolved GitHub issues;
- maintainer answers from closed issues.

### 10.2 Ingestion Pipeline

```text
fetch source docs/issues
  ↓
clean text
  ↓
split by markdown sections / issue structure
  ↓
create chunks with metadata
  ↓
embed chunks
  ↓
store chunks + embeddings in pgvector
  ↓
build/update sparse index
```

### 10.3 Chunking Strategy

Do not use naive fixed-size chunks as final strategy.

Recommended:
- markdown heading-aware chunking for docs;
- issue-aware chunking for GitHub issues:
  - title;
  - issue body;
  - maintainer accepted answer;
  - final resolution comment.

Metadata per chunk:
- repo;
- source_type;
- issue_number;
- label;
- resolved;
- created_at;
- closed_at;
- section_title;
- author_type;
- technologies/entities.

### 10.4 Hybrid Retrieval

Run two retrieval systems in parallel:
- dense vector search through pgvector;
- sparse keyword/BM25 search.

Then fuse results:
```text
final_score = alpha * dense_score + beta * sparse_score
```

Tune `alpha` and `beta` on the RAG golden set.

### 10.5 Reranking

After hybrid retrieval returns top 20, rerank with a cross-encoder or LLM judge to select top 5.

### 10.6 Query Rewriting

Before retrieval:
- use conversation context;
- use NER extracted entities;
- rewrite vague question into a better search query.

Example:
```text
Input: "upload crashes"
Context: current issue mentions FastAPI and Python 3.12
Rewritten query: "FastAPI multipart upload crash Python 3.12"
```

## 11. Classification Plan

### 11.1 Labels

Map original GitHub labels to:
- `bug`
- `feature`
- `docs`
- `question`

The mapping must be documented in `DECISIONS.md`.

### 11.2 Splits

- Stratified where possible.
- Test set must be strictly more recent in time than train.
- Held-out RAG issues must not leak into classifier training.

### 11.3 Models

Compare:
- Classical ML: TF-IDF + Logistic Regression or LinearSVC.
- Fine-tuned transformer: DistilBERT/MiniLM-style encoder.
- LLM baseline: prompt-based classifier.

Metrics:
- accuracy;
- macro-F1;
- per-class F1;
- confusion matrix;
- latency;
- cost.

### 11.4 Deployment Choice

Choose one model for production and defend it with:
- quality;
- latency;
- cost;
- operational simplicity;
- failure cost.

## 12. NER Plan

### 12.1 Entity Types

Extract:
- libraries/frameworks;
- file paths;
- functions/methods;
- classes;
- commands;
- versions;
- errors/exceptions;
- environment names;
- OS/runtime names.

### 12.2 Implementation Options

Recommended first version:
- regex/rule-based extraction for code-shaped entities;
- optional LLM/NER model enhancement later.

Reason:
- predictable;
- easy to test;
- enough for technical text;
- lower scope risk.

## 13. Summarization Plan

Use LLM-driven summarization first.

Output:
- 3–5 sentence summary;
- root problem;
- reproduction signal;
- suspected component;
- requested maintainer action;
- open questions.

For long issue threads:
- summarize comments in chunks;
- produce final summary from chunk summaries.

## 14. Chatbot Plan

### 14.1 Tool List

Tools:
- `classify_issue(issue_title, issue_body)`;
- `extract_entities(text)`;
- `summarize_issue(text)`;
- `rag_search(query, filters)`;
- `write_memory(memory_text, memory_type)`.

### 14.2 Tool Rules

- Every tool has a Pydantic args schema.
- Every tool has a clear docstring.
- Tool errors return structured results.
- Tool calls are traced.
- Tool inputs/outputs are redacted before logs/traces/memory.

### 14.3 Prompt Strategy

Use prompts from files:
- generic system prompt;
- bug triage prompt;
- feature request prompt;
- docs prompt;
- question prompt;
- RAG answer prompt;
- memory write prompt.

Classification can influence which prompt is selected.

## 15. Memory Plan

### 15.1 Short-Term Memory

Storage:
- Redis.

Content:
- recent conversation messages;
- current issue context;
- temporary tool outputs.

TTL:
- recommended first version: 60 minutes.
- justify in `DECISIONS.md`.

### 15.2 Long-Term Memory

Storage:
- Postgres + pgvector.

Recommended memory type:
- semantic memory.

Examples:
- "For this repo, upload crashes on Python 3.12 are often related to Starlette compatibility."
- "Maintainers prefer reproduction steps before suggesting fixes."

Rules:
- no auto-writes;
- explicit `write_memory` tool only;
- every write creates audit log;
- redaction before write.

## 16. Security Plan

### 16.1 Secrets

Use Vault for:
- JWT signing key;
- DB password;
- MinIO credentials;
- LLM keys;
- tracing keys.

`.env` should only hold:
- Vault address;
- Vault token for local dev;
- ports and non-secret local config.

### 16.2 Redaction

Redact before:
- logs;
- traces;
- memory writes;
- MinIO snapshots;
- error responses.

Patterns:
- API keys;
- GitHub tokens;
- JWTs;
- passwords;
- emails if needed;
- Authorization headers;
- database URLs.

### 16.3 Auth

Use:
- `fastapi-users`;
- JWT;
- admin/maintainer roles.

### 16.4 Widget Security

- allowed origins stored in DB;
- CORS derived from widget config;
- CSP `frame-ancestors` derived from allowed origins;
- demo both allowed and blocked host.

## 17. Observability Plan

### 17.1 Structured Logs

Use JSON logs with:
- timestamp;
- level;
- service;
- request_id;
- trace_id;
- user_id where safe;
- event name;
- redacted payload summaries.

No `print()` in services.

### 17.2 Tracing

Trace:
- conversation root;
- LLM calls;
- tool calls;
- retrieval steps;
- reranking;
- model-server calls;
- errors.

### 17.3 Error Handling

Domain exceptions:
- `NotFoundError`;
- `PermissionDeniedError`;
- `ValidationDomainError`;
- `ToolFailureError`;
- `ExternalServiceError`;
- `ModelUnavailableError`.

Map to HTTP responses in one exception handler.

Users see:
```json
{
  "error": {
    "code": "MODEL_UNAVAILABLE",
    "message": "Classifier is temporarily unavailable.",
    "request_id": "..."
  }
}
```

Never expose stack traces.

## 18. Docker Setup

### 18.1 Services

```yaml
services:
  api:
    build: ./apps/api
    depends_on:
      migrate:
        condition: service_completed_successfully
      db:
        condition: service_healthy
      redis:
        condition: service_healthy
      vault:
        condition: service_healthy
      minio:
        condition: service_healthy
      model-server:
        condition: service_healthy

  model-server:
    build: ./apps/model_server

  streamlit:
    build: ./apps/streamlit_app

  widget:
    build: ./apps/widget

  host:
    build: ./apps/host

  migrate:
    build: ./apps/api
    command: alembic upgrade head
    depends_on:
      db:
        condition: service_healthy

  db:
    image: pgvector/pgvector:pg16

  redis:
    image: redis:7

  minio:
    image: minio/minio

  vault:
    image: hashicorp/vault
```

### 18.2 Volumes

Use volumes for:
- Postgres data;
- Redis data if persistence is desired;
- MinIO data;
- Vault dev data if needed.

Networks are for service communication. Volumes are for persistence.

### 18.3 Fresh Clone Setup

```bash
cp .env.example .env
docker compose up --build
```

Expected:
- Vault starts;
- secrets are seeded manually or by dev script;
- migrations run;
- API starts only after dependencies are ready;
- Streamlit available;
- widget host available.

## 19. CI Setup

GitHub Actions should run on every push/PR:

```text
ruff format/check
type-check
unit tests
redaction tests
classification eval
RAG eval
build Docker images
smoke test stack
upload eval_report.json to MinIO or artifact store
```

CI should fail if:
- eval metrics below thresholds;
- eval thresholds disabled or zero;
- redaction test fails;
- tests fail;
- lint/type-check fails.

## 20. Eval Plan

### 20.1 Classification Golden Set

25 hand-curated issues.

Evaluate:
- classical ML;
- fine-tuned transformer;
- LLM baseline.

Metrics:
- macro-F1;
- per-class F1;
- confusion matrix.

### 20.2 RAG Golden Set

25 question / ideal-answer / ground-truth-chunks triples.

Metrics:
- hit@5;
- MRR@10;
- answer relevancy;
- faithfulness.

Hand-label 5 judge outputs yourself and report agreement.

### 20.3 Threshold File

`eval_thresholds.yaml`:
```yaml
classification:
  macro_f1_min: 0.70
  bug_f1_min: 0.65

rag:
  hit_at_5_min: 0.60
  mrr_at_10_min: 0.45
  faithfulness_min: 0.70
  answer_relevancy_min: 0.70
```

Adjust thresholds based on early baseline results. Do not set to zero.

## 21. Example Full Flow

### Scenario

A maintainer logs into Streamlit and asks:

```text
"Summarize this issue, classify it, and tell me if we have seen it before."
```

They paste:

```text
Title: Upload crashes on Python 3.12
Body: When I upload a multipart file using FastAPI, the app crashes with RuntimeError...
```

### Step-by-Step

1. Streamlit sends request to:
   ```text
   POST /chat/messages
   ```

2. API validates JWT:
   - no token → 401;
   - non-maintainer → 403.

3. `ChatService` creates/loads conversation.

4. Redaction layer scans input before logs/traces.

5. `ToolOrchestrator` sends the message to the tool-calling LLM.

6. LLM decides to call:
   - `classify_issue`;
   - `extract_entities`;
   - `summarize_issue`;
   - `rag_search`.

7. `classify_issue` calls model-server:
   ```text
   POST /classify
   ```
   Response:
   ```json
   {"label": "bug", "confidence": 0.91}
   ```

8. `extract_entities` calls model-server:
   ```text
   POST /ner
   ```
   Response includes:
   - FastAPI;
   - Python 3.12;
   - multipart upload;
   - RuntimeError.

9. `summarize_issue` calls model-server:
   ```text
   POST /summarize
   ```

10. `RagService` rewrites query:
    ```text
    "FastAPI multipart upload RuntimeError Python 3.12 resolved issue"
    ```

11. RAG retrieval runs:
    - sparse BM25 search;
    - dense pgvector search;
    - score fusion;
    - reranking;
    - top chunks selected.

12. Retrieved chunks are stored in MinIO snapshot for observability.

13. LLM generates final answer grounded in retrieved chunks.

14. API stores:
    - conversation;
    - messages;
    - trace ID;
    - safe/redacted content.

15. Streamlit displays:
    - classification;
    - issue summary;
    - entities;
    - similar resolved issues;
    - suggested maintainer response;
    - trace link.

### Example Output

```text
Classification: bug (0.91 confidence)

Summary:
The reporter sees a crash during multipart file upload on Python 3.12. The issue appears related to runtime compatibility around the upload stack.

Technical entities:
- FastAPI
- Python 3.12
- multipart upload
- RuntimeError

Similar resolved issues:
- Issue #1842: upload crash on Python 3.12
- Issue #1790: multipart parser compatibility

Suggested maintainer response:
Ask for exact FastAPI, Starlette, and Python versions, then suggest checking the resolved workaround from issue #1842.
```

## 22. Implementation Phases

### Phase 1 — Foundation

- repo structure;
- Docker Compose;
- Postgres + pgvector;
- Redis;
- MinIO;
- Vault;
- FastAPI skeleton;
- model-server skeleton;
- Streamlit skeleton;
- Alembic baseline;
- settings with pydantic-settings;
- structured logging;
- redaction service.

### Phase 2 — Dataset and Models

- choose GitHub repo;
- fetch closed issues;
- label mapping;
- time-aware split;
- classical ML baseline;
- fine-tuned transformer;
- LLM baseline;
- model cards;
- classification eval.

### Phase 3 — RAG

- build corpus;
- chunk docs/issues;
- embeddings;
- sparse retrieval;
- dense retrieval;
- hybrid fusion;
- reranking;
- query rewriting;
- RAG eval.

### Phase 4 — Model Server Tools

- `/classify`;
- `/ner`;
- `/summarize`;
- API model-server client;
- tool wrappers.

### Phase 5 — Chatbot and Memory

- tool-calling LLM;
- prompts as files;
- Redis short-term memory;
- pgvector semantic memory;
- explicit write_memory tool;
- audit logs.

### Phase 6 — Frontends

- Streamlit chat;
- Streamlit memory inspector;
- Streamlit widget config;
- React widget;
- loader script;
- host app.

### Phase 7 — Production Hardening

- tracing;
- redaction test;
- structured errors;
- origin allowlisting;
- CSP;
- CI eval gates;
- smoke tests;
- README/ARCH/DECISIONS/RUNBOOK/EVALS/SECURITY.

## 23. Recommended MVP Cut

If time is limited, keep:
- auth;
- classifier comparison;
- NER basic extraction;
- summarizer;
- hybrid RAG;
- one Streamlit chat;
- one React widget;
- evals in CI;
- redaction test;
- clean architecture.

Cut or simplify:
- complex user invitation flow;
- advanced memory UI;
- multiple widget themes;
- expensive reranker;
- very large dataset.

Do not cut:
- evals;
- architecture separation;
- redaction;
- auth;
- basic widget flow;
- model comparison.

## 24. Demo Script

1. Start stack with Docker Compose.
2. Login as maintainer/admin.
3. Show issue classification.
4. Show summarization and NER.
5. Ask "Have we seen this before?"
6. Show retrieved chunks and generated answer.
7. Write a memory explicitly.
8. Start a new conversation and show recall.
9. Show Streamlit widget config.
10. Open host app with embedded React widget.
11. Show allowed origin works.
12. Show blocked origin fails.
13. Open trace UI for one conversation.
14. Show CI eval report or local eval report.
15. Explain deployment choice and embedding model choice using numbers.

## 25. Success Criteria

The project is successful if:
- the system runs from fresh clone with Docker Compose;
- every route is protected where needed;
- model comparison is reproducible;
- RAG answers are grounded in retrieved chunks;
- evals fail CI when thresholds regress;
- secrets come from Vault;
- logs/traces/memory are redacted;
- admin can configure widget;
- widget is embedded in host app;
- architecture is explainable file-by-file.
