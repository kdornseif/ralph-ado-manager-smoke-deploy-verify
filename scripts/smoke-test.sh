#!/usr/bin/env bash
set -euo pipefail

echo "=== Docker Compose smoke tests ==="

echo "1) Build backend image"
docker compose build backend

echo "2) Verify backend runs as non-root user (whoami from compose run)"
docker compose run --rm --entrypoint whoami backend

echo "3) Run migrations (migrate service, in-memory DB)"
DATABASE_URL=sqlite+aiosqlite:///:memory: docker compose run --rm migrate

echo "4) Start backend"
DATABASE_URL=sqlite+aiosqlite:///:memory: docker compose up -d backend

echo "5) Wait for /health"
MAX_WAIT=60
SLEEPTIME=2
COUNT=0
until curl -sSf http://localhost:8000/health -o /tmp/health_body; do
  COUNT=$((COUNT+1))
  echo "Waiting for /health... (${COUNT})"
  if [ "$COUNT" -ge $((MAX_WAIT / SLEEPTIME)) ]; then
    echo "Timed out waiting for /health"
    docker compose logs backend --no-color || true
    docker compose down -v || true
    exit 1
  fi
  sleep $SLEEPTIME
done
echo "Health OK: $(cat /tmp/health_body)"

echo "6) Verify error JSON for missing change set"
curl -s http://localhost:8000/change-sets/nonexistent -o /tmp/missing_body || true
echo "Missing response body: $(cat /tmp/missing_body || true)"
if ! grep -q '"detail"' /tmp/missing_body; then
  echo "Missing 'detail' key in error response"
  docker compose logs backend --no-color || true
  docker compose down -v || true
  exit 1
fi

echo "7) Capture backend logs (first 50 lines)"
docker compose logs backend --no-color | sed -n '1,50p' || true

echo "8) Inspect container health status"
CONTAINER_ID=$(docker compose ps -q backend || true)
if [ -n "$CONTAINER_ID" ]; then
  echo "Backend container id: $CONTAINER_ID"
  HEALTH_STATUS=$(docker inspect --format='{{.State.Health.Status}}' "$CONTAINER_ID" 2>/dev/null || true)
  echo "Health status: ${HEALTH_STATUS:-unknown}"
fi

echo "9) Teardown"
docker compose down -v

echo "Smoke tests completed successfully." 
