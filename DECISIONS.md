# Decisions

Every final choice must be backed by a number from the relevant golden set or benchmark.

## Dataset

- Chosen repo: `pandas-dev/pandas`.
- Reason: large, mature open-source project with substantial closed issue history, maintainer labels, active docs, and enough volume for time-aware splits.

## Initial Label Mapping

The first mapping is conservative and count-driven. Labels not listed here are ignored until reviewed in the Day 2 notebook inspection cells.

| Target | pandas labels |
| --- | --- |
| `bug` | `Bug`, `Regression` |
| `feature` | `Enhancement`, `Feature`, `API Design`, `Change Default Keyword/Option Request`, `PDEP` |
| `docs` | `Docs`, `Documentation` |
| `question` | `Usage Question`, `Question` |

Class-label precedence is `question > docs > bug > feature` because one GitHub issue can have more than one label. The classifier needs exactly one target label, so mixed-label issues are resolved using the strongest project class.

Example:

```text
["Usage Question", "Bug", "Indexing"] -> question
```

Precedence rationale:

- `question` comes first because issues labeled as usage/support questions should not become bug examples only because the title or body describes confusing or broken-looking behavior.
- `docs` comes next because documentation issues can overlap with enhancement or component labels, but the expected maintainer action is documentation work.
- `bug` comes next because `Bug` and `Regression` are concrete defect labels.
- `feature` comes last because `Enhancement`, `API Design`, and `PDEP` are broader proposal/design labels and can overlap with the other targets.

Do not directly map `Needs Triage`, `Needs Discussion`, `Needs Info`, `Closing Candidate`, `Stale`, `Good first issue`, component labels, or platform labels. Those are workflow, status, component, or environment metadata rather than classification targets.

If a class is sparse after fetching real counts, update this file with the observed counts and revised mapping. `Segfault` can be considered later only with manual review or explicit pairing with a bug-like signal.

## Day 2 Dataset Fetch Strategy

The Day 2 notebook and `scripts/fetch_pandas_issues.py` use a label-balanced fetch rather than only a newest-closed-issues stream.

Reason: GitHub's `/issues` endpoint returns both issues and pull requests, and a newest-updated closed stream can under-sample specific project labels. In the first Colab run, the mixed recent stream produced only 14 mapped `question` examples even though `pandas-dev/pandas` has many historical `Usage Question` issues.

Fetch strategy:

- fetch a recent closed issue stream for general coverage;
- fetch additional closed issues by source labels used in the mapping, including `Usage Question`, `Docs`, `Bug`, `Regression`, `Enhancement`, and `API Design`;
- continue fetching label-specific pages until each mapped class is near the target of 500 examples after pull request filtering and deduplication, or until GitHub has no more pages / the page cap is reached;
- filter out pull requests locally;
- deduplicate by GitHub issue ID before splitting.

Unmapped rows are kept in the raw dataframe only for inspection. They are removed from `mapped_df` and never enter classifier train, validation, test, or golden data.

The mapping review gate remains required after fetch because GitHub label usage changes over time.

## Day 2 Class Balance

The notebook balances the classifier dataset after reserving the RAG holdout and before selecting the classification golden set.

Reason: the fetched mapped counts can still be imbalanced even after label-specific fetching. In the first balanced Colab fetch, mapped counts were approximately `bug=615`, `feature=769`, `docs=149`, and `question=502`. Training directly on that pool would overrepresent feature/bug examples and underrepresent docs.

Classifier balancing strategy:

- reserve RAG issue IDs first;
- require at least 100 available examples per class after the RAG holdout;
- set the classifier target count per class to `min(500, smallest_available_class_count)`;
- sample that many examples per class with the fixed notebook seed;
- build the 25-example classification golden set and chronological train/validation/test splits from this balanced classifier pool.

This keeps the classifier comparison fair while still preserving a separate RAG issue pool.

## Day 2 Split Strategy

The classifier split is per-class chronological, not global chronological.

Reason: a global newest-only test slice can become label-imbalanced when recent pandas issues are dominated by a few labels. In Colab, this produced a test split with many `bug` examples but very few `question` examples, despite the classifier candidate pool being balanced.

Split strategy:

- remove RAG-reserved issue IDs;
- build the reviewed classification golden set;
- for each target class independently, sort by `closed_at`;
- take the newest 20% of that class for test;
- take the preceding 10% of that class for validation;
- use the older remaining examples for training;
- combine class slices and sort each final split by `closed_at`.

This preserves chronology within each label while keeping train, validation, and test class distributions comparable.

## Day 2 MLflow Storage

The Day 2 Colab notebook now uses a real MLflow Tracking Server instead of a Colab-local file store.

Target flow:

```text
Colab -> MLflow Tracking Server -> Postgres metadata + MinIO artifacts
```

Decision:

- Colab reads only `MLFLOW_TRACKING_URI`.
- Colab does not receive Postgres credentials, MinIO credentials, or AWS-style MinIO credentials.
- The `mlflow` compose service stores metadata in the separate `mlflow` database on the existing `db` Postgres service.
- The `mlflow` compose service stores artifacts in the `mlflow-artifacts` MinIO bucket.
- MLflow runs with proxied artifact access through `--serve-artifacts` and `--artifacts-destination s3://mlflow-artifacts`.

Reason: a local file store under `/content` disappears when the Colab runtime is recycled. A server-backed tracking setup preserves runs and artifacts across notebook sessions and matches the product-ready architecture.

The notebook may still create temporary local staging files before calling `mlflow.log_artifact`, but MLflow is the persistent artifact path.

## Architecture

- The compose stack includes a dedicated `model-server` FastAPI inference service for classifier, NER, and summarizer because the project brief requires it.
- The main `api` service orchestrates auth, chat, memory, RAG, widgets, and service-to-service calls to `model-server`.

## Vector Store

- Chosen store: Postgres 16 with pgvector.
- Reason: satisfies the brief, supports RAG vectors and long-term memory in the same database, and avoids adding another vector database service.

## LLM Provider

- Chosen provider: Azure OpenAI.
- Secrets: endpoint, API key, API version, chat deployment, embedding deployment, and judge deployment resolve from Vault.

## Standards

- Use `uv`, typed settings, FastAPI DI, lifespan resources, async I/O, structured logs, Pydantic boundary models, Alembic migrations, and CI tests as required by the standards PDFs.

## Day 2 Classification Comparison

Pending notebook run: `notebooks/day2_dl_track_colab.ipynb`.

The notebook will compare:

- Classical ML: TF-IDF + Logistic Regression.
- Fine-tuned transformer: `distilbert-base-uncased`.
- LLM baseline: Azure OpenAI chat deployment.

The final deployment choice must be filled in only after the notebook produces accuracy, macro-F1, per-class F1, latency, cost, confusion matrices, model card, and eval report on the same chronological test split plus the held-out 25-example golden set.

## Day 2 RAG Holdout

Before classifier training, the notebook reserves a separate resolved-issue pool for future RAG corpus and RAG evaluation work. These reserved issue IDs are excluded from classifier train, validation, test, and golden-set construction.

Classification golden examples and future RAG eval examples must not share raw issue records:

- classification golden examples test label prediction;
- RAG eval examples test retrieval and answer grounding.

## Day 2 NLP Tools

NER is deterministic for Day 2. The tool extracts code-shaped entities such as backticked symbols, Python calls, dotted APIs, file paths, exceptions, and version tokens. Reason: the brief requires integration-only NER, and our target entities are maintainer/code review artifacts rather than generic person/location/organization entities.

Transformer NER such as `dslim/bert-base-NER` was considered and deferred. It is a general-domain CoNLL-style model and is weaker for code symbols without adaptation. We can revisit it later as a hybrid or fine-tuned NER model if the deterministic extractor misses important code entities.

Summarization is Azure OpenAI driven with extractive fallback. Reason: Azure OpenAI is the selected LLM provider, while fallback keeps the tool available during local development or Azure outages.

## Day 2 Classifier Serving

The `model-server` `/classify` endpoint must use the trained Hugging Face classifier artifact, not the Day 1 rule-based scaffold. `CLASSIFIER_ARTIFACT_URI` points to either a local unpacked model directory or an MLflow artifact URI such as `runs:/<run_id>/models/distilbert_classifier`. MLflow downloads artifacts from the MinIO-backed artifact store, so the model-server does not hardcode MinIO object paths.

If `CLASSIFIER_ARTIFACT_URI` is missing or invalid, `/classify` returns 503 with a clear configuration error. This is intentional: silent fallback to a deterministic classifier would invalidate Day 2 model comparison results.

## Day 3 RAG — Golden Dataset

**File:** `data/golden/rag_golden.jsonl` — 25 entries, manually curated.

### Design rationale

The golden set is the stable ground truth used to tune and compare every RAG pipeline variant (D1–D5). It is written once and does not regenerate automatically. The eval dataset that feeds RAGAS is separate and regenerates on every pipeline run (see Eval Pipeline below).

### Query design

Queries are written in human style — the way a user would type in a support chat — not as documentation titles. Approximately one third are intentionally vague (e.g. "fillna isn't doing anything on my filtered rows") to stress-test the entity-augmented rewrite step (D4). The rest range from casual to specific.

### Schema

| Field | Description |
|---|---|
| `id` | Stable integer ID |
| `query` | Human-style user question |
| `label` | `bug` / `feature` / `doc` / `question` — mirrors the classifier target labels |
| `tags` | Keyword list used for keyword-based hit@5 and MRR@10 in `run_rag_eval.py` |
| `reference_issue_number` | GitHub issue number of the corpus document that contains the authoritative answer (`null` for off-topic queries) |
| `reference_answer` | Verbatim maintainer answer from that issue — used as RAGAS ground truth for `context_recall` and `context_precision` |
| `reference_url` | GitHub URL of the source issue |

### Composition

- **21 corpus-grounded queries** — each linked to a real corpus issue with a substantive maintainer answer, covering bugs, feature requests, docs questions, and usage questions across diverse pandas topics.
- **4 no-corpus queries** — about topics not present in the corpus (polars comparison, pandas installation, scikit-learn integration, unrelated database question). These measure false-positive retrieval: the system should return low-confidence or no results.

### What is NOT in the golden set

The golden set does not contain generated answers, retrieved contexts, or pipeline outputs. Those belong in the eval dataset (see below), which is produced by running the full pipeline against these 25 queries.

---

## Day 3 RAG — Eval Pipeline

The evaluation is a two-phase process. The golden set is phase 1 and is stable. The eval dataset is phase 2 and regenerates whenever the pipeline changes.

### Phase 1 — Golden dataset (done)

`data/golden/rag_golden.jsonl` — 25 queries with ground-truth references. Built manually from corpus scan. Does not change unless the corpus is re-ingested with fundamentally different content.

### Phase 2 — Eval dataset (built after chatbot is implemented)

A script reads every query from the golden set, runs it through the full RAG pipeline in order, and stores the results:

```
query → classifier → NER → rewrite → hybrid retrieval → rerank → answer generation
```

Output per row: `query`, `rewritten_query`, `predicted_label`, `extracted_entities`, `retrieved_chunks`, `generated_answer`, `reference_answer`, `reference_issue_number`.

Written to `data/eval/rag_eval_dataset.jsonl`.

### Phase 3 — RAGAS evaluation

RAGAS runs on the eval dataset using Azure OpenAI as the judge:

| Metric | Measures |
|---|---|
| `faithfulness` | Is the generated answer grounded in the retrieved chunks? |
| `answer_relevancy` | Does the answer address the query? |
| `context_recall` | Do the retrieved chunks cover the reference answer? |
| `context_precision` | Are retrieved chunks relevant (low noise)? |

The four no-corpus queries are evaluated separately: expected behaviour is low context precision and low faithfulness.

Results are logged to MLflow experiment `rag-pipeline-comparison` under the existing parent/child run structure in `scripts/run_rag_eval.py`.

---

## Day 3 RAG — D1: Chunking Strategy

**Chosen: Issue-aware + markdown heading-aware chunking. Not naive fixed-size.**

For each GitHub resolved issue, up to 3 chunks are stored under one `document_id`:
- `chunk_type=issue_body`: `{title}\n\n{body}` — the reporter's description
- `chunk_type=maintainer_answer`: first comment where `author_association` ∈ {OWNER, MEMBER, COLLABORATOR}
- `chunk_type=resolution`: last closing comment if different from the maintainer_answer (nullable)

For pandas markdown docs, chunks are split on `##` and `###` headings. One chunk per section, with section title stored in metadata. If a section exceeds 400 tokens, it is split on paragraph breaks while carrying the heading forward.

Alternative considered: naive 512-token fixed-size sliding window with 50-token overlap.

Rationale: Issue body and maintainer answer are semantically distinct retrieval units. A fixed-size chunker cuts across the body/answer boundary and buries the authoritative maintainer response inside a mid-document chunk. Heading-aware doc chunking preserves the natural topical grouping in pandas docs.

Numbers (to be filled after first eval run against 25-query golden set):
- Naive fixed-size baseline hit@5: _TBD_
- Issue-aware chunking hit@5: _TBD_
- Delta: _TBD_

## Day 3 RAG — D2: Embedding Model

**Chosen: `text-embedding-3-small`. Compared against `text-embedding-ada-002`.**

Both produce 1536-dimensional vectors — schema is fixed regardless of choice. `text-embedding-3-small` is newer, cheaper per token, and Anthropic's own evaluations show it meets or exceeds ada-002 on most semantic tasks.

Comparison method: dense-only naive retrieval hit@5 and MRR@10 on the 25-query golden set. Results logged to MLflow experiment `rag-embedding-comparison`.

Decision rule: if ada-002 scores ≥ 5% higher hit@5, switch. Otherwise keep `text-embedding-3-small`.

Numbers (to be filled after running `scripts/compare_embeddings.py`):
- `text-embedding-3-small` hit@5: _TBD_ | MRR@10: _TBD_ | latency p50: _TBD_ ms
- `text-embedding-ada-002` hit@5: _TBD_ | MRR@10: _TBD_ | latency p50: _TBD_ ms
- Winner: _TBD_

## Day 3 RAG — D3: Hybrid Retrieval — Weighted Alpha

**Chosen: weighted linear fusion over dense (pgvector cosine) + sparse (tsvector BM25-like).**

Fusion formula:
```
final_score = alpha * norm(dense_score) + (1 - alpha) * norm(sparse_score)
```

Both scores are min-max normalised within their respective result lists before blending. Alpha is tuned via grid search over `{0.0, 0.2, 0.4, 0.6, 0.8, 1.0}` on the 25-query golden set and logged to MLflow experiment `rag-alpha-tuning`.

Expected range: alpha ≈ 0.6–0.8. Dense dominates for semantic queries; sparse catches exact identifiers like `GroupBy.transform` or `DataFrame.merge`.

Alternatives considered:
- Pure dense (alpha=1.0): baseline. Good for semantic similarity, misses exact API token matches.
- Reciprocal Rank Fusion (RRF): simpler but less interpretable and no continuous tuning knob.

Numbers (to be filled after running the grid search):
- alpha=1.0 (dense-only) hit@5: _TBD_
- Best alpha hit@5: _TBD_ | alpha value: _TBD_
- Delta over dense-only: _TBD_

## Day 3 RAG — D4: Query Technique — Entity-Augmented Rewriting

**Chosen: entity-augmented query expansion via one Azure OpenAI chat call. Not HyDE.**

Rewrite prompt:
```
system: You rewrite search queries for a technical documentation retrieval system.
user:   Original query: "{query}"
        Extracted entities: {entities}
        Conversation context: {last_2_turns}
        Rewrite as a specific, entity-rich search query. Return only the query.
```

Skipped when both `entities` and `conversation_context` are empty — zero cost in that case.

HyDE (Hypothetical Document Embeddings) was considered and rejected. HyDE requires one full LLM generation per query to produce a hypothetical answer, then embeds that answer. On technical debugging queries like "KeyError in groupby with NaN," the rewritten query and a HyDE answer converge to similar content, so HyDE's added latency (~300ms for a chat completion) is not justified by the marginal quality delta on this corpus.

Numbers (to be filled after running `scripts/run_rag_eval.py`):
- Without rewrite hit@5: _TBD_
- With entity-augmented rewrite hit@5: _TBD_
- Delta: _TBD_
- Rewrite latency p50: _TBD_ ms | HyDE estimated latency: ~300ms

## Day 3 RAG — D5: Reranker — Cross-Encoder Model Choice

**Chosen: `cross-encoder/ms-marco-MiniLM-L-6-v2`. Not an LLM. Not the L-12 variant.**

The reranker receives the top-20 hybrid-fused results and scores each (query, chunk_content) pair. Results are sorted descending and the top-`retrieval_top_k` chunks are returned.

Model details:
- Trained on MS MARCO (1M QA pairs) — strong passage relevance signal
- 22M parameters, 6 transformer layers
- CPU inference ~80ms for 20 pairs in `asyncio.to_thread`
- Loaded once at model-server lifespan

Alternative: `cross-encoder/ms-marco-MiniLM-L-12-v2` (12 layers, ~44M params, ~150ms/20 pairs).

Rejection rationale for L-12: double the inference time with marginal quality improvement on this corpus. MS MARCO evaluations show L-6 at 39.0 MRR@10 vs L-12 at 39.7 — a 0.7-point gain that does not justify the +70ms per request.

LLM-based reranking was considered and rejected: an LLM reranker (e.g., GPT-4-class scoring each passage) adds 1–2 seconds per request for every 20 passages and introduces non-determinism. The brief explicitly requires a non-LLM reranker.

Fallback: if the model-server `/rerank` endpoint is unreachable, the service returns the top-k results in fused-score order. This is covered by `tests/services/test_rag_service.py::test_rag_service_rerank_fallback_on_error`.

Numbers (to be filled after running `scripts/run_rag_eval.py`):
- Hybrid without reranking hit@5: _TBD_
- Hybrid + cross-encoder reranking hit@5: _TBD_
- Delta: _TBD_
- L-6 inference latency p50 (20 pairs): ~80ms | L-12 estimated: ~150ms
