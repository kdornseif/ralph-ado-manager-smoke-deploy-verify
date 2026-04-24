# Next Epic: Production Deployment and CI Readiness

Make ADO Manager operable by platform teams: produce production container images for backend and frontend, add a CI workflow that builds and verifies those images on every push, and harden runtime behaviour so operators can deploy and run the service without developer hand-holding.

Backend: provide a production-grade multi-stage Dockerfile for the FastAPI service, ensure environment-driven configuration and graceful startup/shutdown with structured JSON logs and consistent JSON error responses, and add an image build step to CI that validates the container boots and applies migrations.

Frontend: produce a Dockerfile and nginx-based production image for the Vite app with a small entrypoint that injects VITE_API_BASE_URL at runtime, and add a React error boundary to surface recoverable UI failures with telemetry-friendly error payloads.

Tests: add a CI job that runs backend pytest and frontend npm tests, build the production images and run a lightweight docker-compose smoke test that verifies the frontend can reach the backend, and fail the pipeline on regressions.

Documentation: update README.md with a docker-compose quickstart, document the runtime env injection and CI workflow, and add an operations note describing log access, container restart policy, and safe migration/rollback guidance.

This epic advances requirements.md sections 5.2 and 5.4 while addressing the operational concerns in section 4.2.
