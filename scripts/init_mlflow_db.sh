#!/bin/sh
set -eu

APP_DB="${POSTGRES_DB:-maintainers_copilot}"
APP_USER="${POSTGRES_USER:-postgres}"
MLFLOW_DB="${MLFLOW_DB_NAME:-mlflow}"

echo "Ensuring MLflow database exists: ${MLFLOW_DB}"

exists="$(
  psql -h db -U "${APP_USER}" -d "${APP_DB}" -tAc \
    "SELECT 1 FROM pg_database WHERE datname = '${MLFLOW_DB}'"
)"

if [ "${exists}" = "1" ]; then
  echo "MLflow database already exists: ${MLFLOW_DB}"
else
  psql -h db -U "${APP_USER}" -d "${APP_DB}" -v ON_ERROR_STOP=1 -c \
    "CREATE DATABASE \"${MLFLOW_DB}\""
  echo "Created MLflow database: ${MLFLOW_DB}"
fi
