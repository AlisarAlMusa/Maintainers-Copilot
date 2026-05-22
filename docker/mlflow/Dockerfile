FROM python:3.11-slim@sha256:2c285c669cc837aa3bcf1af23ea1932b7b5214f9c9d3aad22417446ad91cb4fb

WORKDIR /srv/mlflow

RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    UV_HTTP_TIMEOUT=300 uv sync --only-group mlflow-server --frozen

ENV PATH="/srv/mlflow/.venv/bin:$PATH"

EXPOSE 5000
