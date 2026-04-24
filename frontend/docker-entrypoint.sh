#!/bin/sh
set -e

# Inject runtime environment configuration into a JavaScript snippet loaded by
# index.html before the React bundle. This allows VITE_API_BASE_URL to be set
# at container start without rebuilding the image.
API_BASE="${VITE_API_BASE_URL:-/api}"

cat > /usr/share/nginx/html/env-config.js <<EOF
window.__ENV__ = { VITE_API_BASE_URL: "${API_BASE}" };
EOF

exec nginx -g "daemon off;"
