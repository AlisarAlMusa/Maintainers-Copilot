# Notebooks

## Day 2 DL Track

Use `day2_dl_track_colab.ipynb` in Google Colab with a T4 GPU runtime.

The notebook is designed to:

- load pandas issues from the cloned repo, an uploaded local file, or GitHub fallback fetch;
- build a verified 25-example classification golden set;
- compare classical ML, DistilBERT, and Azure OpenAI baselines on the same split;
- log metrics, artifacts, and notebook-level trace events to MLflow;
- emit repo-ready outputs for `DECISIONS.md`, `EVALS.md`, model card, golden data, and eval reports.

Required Colab secrets for the Azure OpenAI baseline:

- `AZURE_OPENAI_ENDPOINT`
- `AZURE_OPENAI_API_KEY`
- `AZURE_OPENAI_API_VERSION`
- `AZURE_OPENAI_CHAT_DEPLOYMENT`

Optional Colab secret for GitHub fetching:

- `GITHUB_TOKEN`

## MLflow Storage

The notebook requires a remote/local MLflow Tracking Server URI:

```text
MLFLOW_TRACKING_URI=https://<ngrok-url-or-mlflow-host>
```

Colab talks only to MLflow. The MLflow server writes metadata to Postgres and artifacts to MinIO. See [../docs/COLAB_MLFLOW_SETUP.md](../docs/COLAB_MLFLOW_SETUP.md).
