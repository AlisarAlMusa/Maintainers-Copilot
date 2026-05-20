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
