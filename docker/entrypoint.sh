#!/bin/sh
# Bring the database up to date, then start the app (or run the command given, e.g. the CLI).
set -e
mkdir -p "${APP_DATA_DIR:-/app/backend/data}"
alembic upgrade head
exec "$@"
