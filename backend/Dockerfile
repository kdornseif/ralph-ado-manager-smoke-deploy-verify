# Stage 1: build -- install package and runtime dependencies
FROM python:3.11-slim AS builder

WORKDIR /build

# Copy dependency manifest and source before installing
COPY pyproject.toml ./
COPY src/ ./src/

# Install runtime dependencies only (no dev extras)
RUN pip install --no-cache-dir .

# ---------------------------------------------------------------
# Stage 2: runtime -- lean image with no build tooling
# ---------------------------------------------------------------
FROM python:3.11-slim AS runtime

# Create a non-root user for running the service
RUN useradd --system --no-create-home --shell /usr/sbin/nologin appuser

WORKDIR /app

# Copy application source from the builder so the runtime python can find the package
COPY --from=builder /build/src /app/src
ENV PYTHONPATH=/app/src

# Copy installed packages and the uvicorn binary from the builder
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin/uvicorn /usr/local/bin/uvicorn

# Give appuser ownership of the working directory so SQLite can write the DB file
# Ensure directory exists, make ownership recursive and set permissive write bits for the app user
RUN mkdir -p /app && chown -R appuser:appuser /app && chmod 755 /app

# Expose API port
EXPOSE 8000

# Database defaults to /app/ralph_ado.db inside the container.
# Mount a host directory or named volume here to persist data across restarts:
#   docker run -v ralph_data:/app ralph-ado-backend
# Override DATABASE_URL to point elsewhere if needed.

HEALTHCHECK --interval=10s --timeout=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=5)"

USER appuser

CMD ["uvicorn", "ralph_ado.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
