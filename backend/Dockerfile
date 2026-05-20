FROM python:3.11-slim

WORKDIR /srv/app

COPY pyproject.toml README.md ./
RUN pip install --no-cache-dir uv && uv pip install --system -e ".[dev]"

COPY backend ./backend
COPY eval_thresholds.yaml ./

ENV PYTHONPATH=/srv/app/backend
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
