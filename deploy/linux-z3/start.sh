#!/usr/bin/env bash
set -euo pipefail
umask 077

ROOT="$(cd -- "$(dirname -- "$0")" && pwd)"
cd -- "$ROOT"

if [[ ! -f config.env ]]; then
  echo "Missing config.env; create it from config.env.example and set SECRET_KEY."
  exit 1
fi

set -a
. ./config.env
set +a

if [[ -z "${SECRET_KEY:-}" ]]; then
  echo "SECRET_KEY is empty; generate a random value before starting."
  exit 1
fi

mkdir -p data/archives logs run
export DATABASE_URL="sqlite:///$ROOT/data/zhidao.db"
export SOURCE_ARCHIVE_DIR="$ROOT/data/archives"
export WEB_DIST_DIR="$ROOT/dist"
export PYTHONUNBUFFERED=1
export TZ=Asia/Shanghai
export PATH="/usr/local/bin:/usr/bin:/bin:$PATH"

if [[ ! -x .venv/bin/python ]]; then
  python3 -m venv .venv
fi
if [[ ! -f .venv/.dependencies-ready ]]; then
  .venv/bin/python -m pip install --no-index --find-links "$ROOT/wheelhouse" \
    -r api/requirements.txt uvloop==0.23.0
  touch .venv/.dependencies-ready
fi

if [[ ! -f data/zhidao.db ]]; then
  (
    cd api
    ../.venv/bin/python -m alembic upgrade head
    ../.venv/bin/python -m app.seeds.seed
  )
fi

if [[ -f run/z3.pid ]] && kill -0 "$(cat run/z3.pid)" 2>/dev/null; then
  echo "Z3 is already running with PID $(cat run/z3.pid)."
  exit 0
fi

(
  cd api
  nohup ../.venv/bin/python -m uvicorn z3_app:app \
    --host 127.0.0.1 --port "$PORT" \
    >> "$ROOT/logs/z3.log" 2>&1 &
  echo $! > "$ROOT/run/z3.pid"
)

for _ in {1..30}; do
  if curl -fsS --max-time 2 "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then
    echo "Z3 ready: http://127.0.0.1:$PORT"
    exit 0
  fi
  sleep 1
done

echo "Z3 did not become healthy; inspect logs/z3.log"
exit 1
