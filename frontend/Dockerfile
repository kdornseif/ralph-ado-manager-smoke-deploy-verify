# Stage 1: build -- install dependencies and produce the Vite static bundle
FROM node:20-alpine AS builder

WORKDIR /app

# Copy manifests first to maximize layer cache reuse
COPY package.json package-lock.json ./
RUN npm ci

# Copy source and build
COPY . .
RUN npm run build

# ---------------------------------------------------------------
# Stage 2: runtime -- serve the dist with nginx
# ---------------------------------------------------------------
FROM nginx:1.27-alpine AS runtime

# Install wget so the entrypoint can poll backend /health before starting nginx
RUN apk add --no-cache wget

# Replace the default nginx config with the SPA-routing config
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copy the Vite build output
COPY --from=builder /app/dist /usr/share/nginx/html

# Copy and register the entrypoint script
COPY docker-entrypoint.sh /docker-entrypoint.sh
RUN chmod +x /docker-entrypoint.sh

EXPOSE 80

ENTRYPOINT ["/docker-entrypoint.sh"]
