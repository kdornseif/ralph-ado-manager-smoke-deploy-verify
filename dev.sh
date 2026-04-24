#!/usr/bin/env bash
# dev.sh - Start the ADO Manager backend and frontend concurrently.
set -e

ROOT="$(cd "$(dirname "$0")" && pwd)"

echo ""
echo "  ADO Manager Dev Server"
echo "  Backend  -> http://localhost:8000"
echo "  Frontend -> http://localhost:5173"
echo ""

cleanup() {
  echo "Shutting down..."
  kill "$BACKEND_PID" "$FRONTEND_PID" 2>/dev/null || true
  wait "$BACKEND_PID" "$FRONTEND_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

cd "$ROOT/backend"
if [ ! -d ".venv" ]; then
  echo "[backend] Creating virtualenv..."
  python3 -m venv .venv
  .venv/bin/pip install -e ".[dev]" -q
fi
.venv/bin/uvicorn ralph_ado.main:app --reload --host 0.0.0.0 --port 8000 &
BACKEND_PID=$!

cd "$ROOT/frontend"
if [ ! -d "node_modules" ]; then
  echo "[frontend] Installing npm dependencies..."
  npm install
fi
npm run dev &
FRONTEND_PID=$!

wait "$BACKEND_PID" "$FRONTEND_PID"
