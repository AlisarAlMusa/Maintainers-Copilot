FROM python:3.11-slim

WORKDIR /srv/mlflow

RUN pip install --no-cache-dir uv \
    && uv pip install --system --no-cache-dir \
        "boto3>=1.34.0" \
        "mlflow>=2.14.0" \
        "psycopg2-binary>=2.9.0"

EXPOSE 5000
