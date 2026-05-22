FROM python:3.11-slim@sha256:2c285c669cc837aa3bcf1af23ea1932b7b5214f9c9d3aad22417446ad91cb4fb

WORKDIR /srv/app

RUN pip install --no-cache-dir uv
COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv UV_HTTP_TIMEOUT=300 uv sync --only-group backend --frozen

COPY backend ./backend
COPY eval_thresholds.yaml ./

ENV PATH="/srv/app/.venv/bin:$PATH"
ENV PYTHONPATH=/srv/app/backend
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
