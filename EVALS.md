# Evaluation Plan

## Classification

- Golden set: 25 hand-curated closed issues, separate from the training and chronological test split.
- Models compared on the same split:
  - classical ML baseline,
  - fine-tuned transformer,
  - Azure OpenAI baseline.
- Day 2 notebook: `notebooks/day2_dl_track_colab.ipynb`.
- Repo outputs from the notebook:
  - `data/golden/classification_golden.jsonl`,
  - `eval_reports/classification_eval_report.json`,
  - `docs/model_cards/classifier_distilbert.md`,
  - `artifacts/classifier_manifest.json`,
  - predictions and traces as MLflow artifacts.
- Metrics:
  - accuracy,
  - macro-F1,
  - per-class F1,
  - confusion matrix,
  - latency,
  - estimated cost.

## RAG

- Golden set: 25 question / ideal-answer / ground-truth-chunks triples.
- Source issue pool: resolved pandas issues reserved before classifier splitting.
- Each source issue should preserve `document_id`, `repo`, `issue_number`, `title`, `issue_body`, `labels`, `closed_at`, `html_url`, `comments`, `maintainer_comments`, `resolution_summary`, and `source_type = resolved_issue`.
- The `ideal_answer` field is eval-only evidence and must never be inserted into the retrieval corpus.
- Metrics:
  - hit@5,
  - MRR@10,
  - faithfulness,
  - answer relevancy,
  - manual agreement on 5 hand-labeled examples.

## CI Gates

- Thresholds live in `eval_thresholds.yaml`.
- CI fails when metrics regress below thresholds.
- `eval_report.json` is written every run and later stored in MinIO.

## Leakage Rules

- Held-out RAG issues do not appear in classifier training.
- Evaluation answers are never indexed into the retrieval corpus.
- Splits happen before any aggregate feature engineering.
