FROM python:3.11-slim

WORKDIR /srv/app

COPY pyproject.toml README.md ./
RUN pip install --no-cache-dir uv && uv pip install --system -e ".[dev]"

COPY model_server ./model_server

ENV PYTHONPATH=/srv/app/model_server
EXPOSE 8001

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
