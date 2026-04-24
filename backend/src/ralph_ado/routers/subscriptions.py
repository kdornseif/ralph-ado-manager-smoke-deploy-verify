from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ralph_ado.database import get_db
from ralph_ado.models.subscription import SubscriptionORM
from ralph_ado.schemas.subscription import SubscriptionCreate, SubscriptionRead

router = APIRouter(prefix="/subscriptions", tags=["subscriptions"])


@router.post("", response_model=SubscriptionRead, status_code=201)
async def create_subscription(
    body: SubscriptionCreate,
    session: AsyncSession = Depends(get_db),
) -> SubscriptionORM:
    row = SubscriptionORM(
        subscriber=body.subscriber,
        artifact_prefix=body.artifact_prefix,
    )
    session.add(row)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Subscription already exists")
    await session.refresh(row)
    return row


@router.get("", response_model=list[SubscriptionRead])
async def list_subscriptions(
    subscriber: str,
    session: AsyncSession = Depends(get_db),
) -> list[SubscriptionORM]:
    result = await session.execute(
        select(SubscriptionORM).where(SubscriptionORM.subscriber == subscriber)
    )
    return list(result.scalars().all())


@router.delete("/{subscription_id}", status_code=204)
async def delete_subscription(
    subscription_id: int,
    session: AsyncSession = Depends(get_db),
) -> Response:
    row = await session.get(SubscriptionORM, subscription_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Subscription not found")
    await session.delete(row)
    await session.flush()
    return Response(status_code=204)
