#!/bin/sh
set -e

echo "Running Alembic migrations..."
alembic upgrade head

PORT_TO_BIND="${PORT:-8000}"
echo "Starting CampusHire on port ${PORT_TO_BIND}..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT_TO_BIND}"
