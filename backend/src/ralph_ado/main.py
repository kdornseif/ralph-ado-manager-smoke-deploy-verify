import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

import ralph_ado.models  # noqa: F401 - registers ORM models with Base
from ralph_ado.config import settings
from ralph_ado.database import init_db
from ralph_ado.logging_config import configure_logging
from ralph_ado.routers import ado as ado_router
from ralph_ado.routers import change_sets as change_sets_router
from ralph_ado.routers import notifications as notifications_router
from ralph_ado.routers import proposals as proposals_router
from ralph_ado.routers import subscriptions as subscriptions_router

logger = logging.getLogger(__name__)


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Log each HTTP request and its response as a single structured JSON line."""

    async def dispatch(self, request: Request, call_next):
        start = time.monotonic()
        try:
            response = await call_next(request)
        except Exception as exc:
            duration_ms = round((time.monotonic() - start) * 1000, 2)
            query = request.url.query or ""
            logger.error(
                "Unhandled exception on %s %s",
                request.method,
                request.url.path,
                exc_info=exc,
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "query_string": query,
                    "status_code": 500,
                    "duration_ms": duration_ms,
                },
            )
            return JSONResponse(
                status_code=500,
                content={"detail": "Internal server error", "status_code": 500},
            )
        duration_ms = round((time.monotonic() - start) * 1000, 2)
        query = request.url.query or ""
        logger.info(
            "%s %s -> %s",
            request.method,
            request.url.path,
            response.status_code,
            extra={
                "method": request.method,
                "path": request.url.path,
                "query_string": query,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging(settings.log_level)
    await init_db()
    yield


app = FastAPI(title="ADO Manager API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(RequestLoggingMiddleware)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """Return a consistent JSON body that always includes 'status_code'."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "status_code": exc.status_code},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch all unhandled exceptions, log them, and return a safe JSON 500."""
    logger.error("Unhandled exception on %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "status_code": 500},
    )


app.include_router(ado_router.router)
app.include_router(change_sets_router.router)
app.include_router(proposals_router.router)
app.include_router(subscriptions_router.router)
app.include_router(notifications_router.router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}
