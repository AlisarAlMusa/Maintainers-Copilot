FROM python:3.11-slim

WORKDIR /srv/app

RUN pip install --no-cache-dir uv
COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv UV_HTTP_TIMEOUT=300 uv sync --only-group streamlit-app --frozen

COPY frontend/streamlit ./frontend/streamlit

ENV PATH="/srv/app/.venv/bin:$PATH"
EXPOSE 8501

CMD ["streamlit", "run", "frontend/streamlit/app.py", "--server.address", "0.0.0.0"]
