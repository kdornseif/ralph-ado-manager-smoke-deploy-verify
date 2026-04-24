from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ralph_ado.database import get_db
from ralph_ado.models.notification import NotificationORM
from ralph_ado.schemas.notification import NotificationRead

router = APIRouter(prefix="/notifications", tags=["notifications"])

_MAX_LIMIT = 200


@router.get("", response_model=list[NotificationRead])
async def list_notifications(
    subscriber: str = Query(..., min_length=1),
    limit: int = Query(default=50, ge=1, le=_MAX_LIMIT),
    session: AsyncSession = Depends(get_db),
) -> list[NotificationORM]:
    result = await session.execute(
        select(NotificationORM)
        .where(NotificationORM.subscriber == subscriber)
        .order_by(NotificationORM.created_at.desc())
        .limit(limit)
    )
    return list(result.scalars().all())
