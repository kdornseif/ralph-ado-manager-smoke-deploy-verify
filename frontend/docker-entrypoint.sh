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

exec nginx -g "daemon off;"
