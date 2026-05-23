FROM python:3.11-slim@sha256:2c285c669cc837aa3bcf1af23ea1932b7b5214f9c9d3aad22417446ad91cb4fb

WORKDIR /srv/app

RUN pip install --no-cache-dir uv
COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv UV_HTTP_TIMEOUT=300 uv sync --only-group streamlit-app --frozen

COPY frontend/streamlit ./frontend/streamlit

# Theme — applied before our custom CSS so Streamlit's defaults don't fight us
ENV STREAMLIT_THEME_BASE=dark \
    STREAMLIT_THEME_PRIMARY_COLOR=#2F81F7 \
    STREAMLIT_THEME_BACKGROUND_COLOR=#0D1117 \
    STREAMLIT_THEME_SECONDARY_BACKGROUND_COLOR=#161B22 \
    STREAMLIT_THEME_TEXT_COLOR=#E6EDF3 \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false \
    STREAMLIT_SERVER_HEADLESS=true

ENV PATH="/srv/app/.venv/bin:$PATH"
EXPOSE 8501

CMD ["streamlit", "run", "frontend/streamlit/app.py", "--server.address", "0.0.0.0"]
