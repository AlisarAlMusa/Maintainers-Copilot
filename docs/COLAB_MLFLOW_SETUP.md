# Colab MLflow Setup

Day 2 Colab training should log to the local MLflow Tracking Server, not to a temporary
Colab file store.

## Start Local MLflow Infra

```bash
cp .env.example .env
docker compose up -d db postgres-init minio minio-init mlflow
```

Open:

- MLflow UI: `http://localhost:5000`
- MinIO console: `http://localhost:9001`

If local port `5000` is already in use, set these in `.env` before starting compose:

```bash
MLFLOW_PORT=5001
MLFLOW_TRACKING_URI=http://localhost:5001
```

Then use `http://localhost:5001` for the MLflow UI.

The local MLflow service must allow the tunnel host. For ngrok development, `.env` includes:

```bash
MLFLOW_SERVER_ALLOWED_HOSTS=localhost:*,127.0.0.1:*,*.ngrok-free.app,*.ngrok-free.dev,*.ngrok.app
MLFLOW_SERVER_CORS_ALLOWED_ORIGINS=https://*.ngrok-free.app,https://*.ngrok-free.dev,https://*.ngrok.app,http://localhost:*
```

Restart the `mlflow` service after changing these values.

## Expose MLflow To Colab

Colab cannot reach `localhost` on your machine directly. Use a tunnel such as ngrok:

```bash
ngrok http 5000
```

If you changed `MLFLOW_PORT`, tunnel that port instead:

```bash
ngrok http 5001
```

Copy the HTTPS forwarding URL, for example:

```text
https://abc123.ngrok-free.app
```

In Colab, add a secret:

```text
MLFLOW_TRACKING_URI=https://abc123.ngrok-free.app
```

The notebook reads this value and runs:

```python
import mlflow

mlflow.set_tracking_uri("https://<ngrok-url>")
mlflow.set_experiment("day2-dl-track")
```

## Colab Secrets

The Day 2 notebook resolves secrets through `google.colab.userdata` first, then falls
back to environment variables. Add these in the Colab Secrets panel.

Required for every notebook run:

| Secret | Used For | Example |
| --- | --- | --- |
| `MLFLOW_TRACKING_URI` | Connect Colab to the MLflow Tracking Server through ngrok or another tunnel. | `https://abc123.ngrok-free.app` |

Required for the Azure OpenAI baseline:

| Secret | Used For |
| --- | --- |
| `AZURE_OPENAI_ENDPOINT` | Azure OpenAI resource endpoint. |
| `AZURE_OPENAI_API_KEY` | Azure OpenAI API authentication. |
| `AZURE_OPENAI_API_VERSION` | Azure OpenAI API version for the SDK client. |
| `AZURE_OPENAI_CHAT_DEPLOYMENT` | Chat model deployment used for the LLM classifier baseline. |

Optional:

| Secret | Used For |
| --- | --- |
| `GITHUB_TOKEN` | Higher GitHub API rate limits while fetching `pandas-dev/pandas` issues. |

Do not add these to Colab:

| Secret / Value | Reason |
| --- | --- |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `MLFLOW_BACKEND_STORE_URI` | Only the MLflow server should talk to Postgres. |
| `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | Only the MLflow server should talk to MinIO. |
| `MLFLOW_S3_ENDPOINT_URL` | Colab should log artifacts through MLflow, not directly to S3/MinIO. |

## What Colab Can Access

Colab talks only to the MLflow Tracking Server.

Colab does not need:

- Postgres host/user/password;
- MinIO endpoint/user/password;
- AWS access keys.

The MLflow server stores:

- metadata, params, metrics, runs, and registry records in Postgres;
- artifacts, model files, reports, predictions, plots, and traces in MinIO.

## Minimal Logging Check

```python
import mlflow

mlflow.set_tracking_uri("https://<ngrok-url>")
mlflow.set_experiment("day2-dl-track")

with mlflow.start_run(run_name="colab-smoke-test"):
    mlflow.log_param("source", "colab")
    mlflow.log_metric("ok", 1.0)
    mlflow.log_text("hello from colab", "smoke/hello.txt")
```

After running, refresh `http://localhost:${MLFLOW_PORT:-5000}` and verify the run appears.

## Security Notes

- Never put MinIO credentials in frontend code.
- Do not put MinIO credentials in Colab for this project flow.
- Do not expose the MinIO console/API publicly through a tunnel.
- Treat ngrok URLs as temporary development endpoints.
