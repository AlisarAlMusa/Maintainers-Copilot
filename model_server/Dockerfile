FROM python:3.11-slim

WORKDIR /srv/app

RUN pip install --no-cache-dir uv
COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv UV_HTTP_TIMEOUT=300 uv sync --only-group model-server --frozen

COPY model_server ./model_server

ENV PATH="/srv/app/.venv/bin:$PATH"
ENV PYTHONPATH=/srv/app/model_server
EXPOSE 8001

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
