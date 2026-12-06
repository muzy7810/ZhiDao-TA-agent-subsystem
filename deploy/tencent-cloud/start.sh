#!/bin/sh
set -eu

if [ "${APP_ENV:-}" != "production" ]; then
    echo 'Tencent Cloud deployment requires APP_ENV=production.' >&2
    exit 1
fi

cd /app
alembic upgrade head
python -m app.seeds.seed
exec uvicorn z3_app:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 1
