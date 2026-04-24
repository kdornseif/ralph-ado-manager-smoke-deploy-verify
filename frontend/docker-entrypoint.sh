#!/bin/sh
set -e

# Inject runtime environment configuration into a JavaScript snippet loaded by
# index.html before the React bundle. This allows VITE_API_BASE_URL to be set
# at container start without rebuilding the image.
API_BASE="${VITE_API_BASE_URL:-/api}"

# Safely JSON-encode the API_BASE value to avoid breaking JS when it contains quotes/newlines
# Escape backslashes, double quotes and newlines
escaped=$(printf '%s' "$API_BASE" | sed -e ':a' -e 'N' -e '$!ba' -e 's/\\/\\\\/g' -e 's/"/\\\"/g' -e 's/\n/\\n/g')

cat > /usr/share/nginx/html/env-config.js <<EOF
window.__ENV__ = { VITE_API_BASE_URL: "${escaped}" };
EOF

# Optionally wait for backend health before starting nginx. Set WAIT_FOR_BACKEND=0 to skip.
WAIT_FOR_BACKEND="${WAIT_FOR_BACKEND:-1}"
if [ "$WAIT_FOR_BACKEND" != "0" ]; then
  # Derive health URL. Allow explicit override via BACKEND_HEALTH_URL.
  HEALTH_URL="${BACKEND_HEALTH_URL:-${VITE_API_BASE_URL:-http://backend:8000}/health}"
  echo "Waiting for backend at: $HEALTH_URL"
  if command -v wget >/dev/null 2>&1; then
    attempts=0
    until wget -q --spider "$HEALTH_URL" || [ $attempts -ge 60 ]; do
      attempts=$((attempts+1))
      sleep 1
    done
    if [ $attempts -ge 60 ]; then
      echo "Timed out waiting for backend at $HEALTH_URL" >&2
      exit 1
    fi
  else
    echo "wget not found; skipping backend wait." >&2
  fi
fi

exec nginx -g "daemon off;"
