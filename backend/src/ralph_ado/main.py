from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import ralph_ado.models  # noqa: F401 - registers ORM models with Base
from ralph_ado.config import settings
from ralph_ado.database import init_db
from ralph_ado.routers import ado as ado_router
from ralph_ado.routers import change_sets as change_sets_router
from ralph_ado.routers import notifications as notifications_router
from ralph_ado.routers import proposals as proposals_router
from ralph_ado.routers import subscriptions as subscriptions_router


@asynccontextmanager
async def lifespan(app: FastAPI):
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


app.include_router(ado_router.router)
app.include_router(change_sets_router.router)
app.include_router(proposals_router.router)
app.include_router(subscriptions_router.router)
app.include_router(notifications_router.router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}
