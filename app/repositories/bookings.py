from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Booking, IdempotencyKey

ACTIVE_STATUSES = ("pending", "confirmed")


class BookingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, booking: Booking) -> Booking:
        self._session.add(booking)
        await self._session.flush()
        return booking

    async def get(self, booking_id: int) -> Booking | None:
        return await self._session.get(Booking, booking_id)

    async def count_active_for_user(self, user_id: int) -> int:
        total = await self._session.scalar(
            select(func.count())
            .select_from(Booking)
            .where(Booking.user_id == user_id, Booking.status.in_(ACTIVE_STATUSES))
        )
        return int(total or 0)

    async def has_overlap(self, resource_id: int, starts_at: datetime, ends_at: datetime) -> bool:
        result = await self._session.scalar(
            select(func.count())
            .select_from(Booking)
            .where(
                Booking.resource_id == resource_id,
                Booking.status.in_(ACTIVE_STATUSES),
                Booking.starts_at < ends_at,
                Booking.ends_at > starts_at,
            )
        )
        return bool(result)

    async def list(
        self,
        *,
        user_id: int,
        limit: int,
        offset: int,
        resource_id: int | None = None,
        status: str | None = None,
        starts_from: datetime | None = None,
        starts_to: datetime | None = None,
        sort_field: str = "starts_at",
        descending: bool = False,
    ) -> tuple[list[Booking], int]:
        conditions = [Booking.user_id == user_id]
        if resource_id is not None:
            conditions.append(Booking.resource_id == resource_id)
        if status is not None:
            conditions.append(Booking.status == status)
        if starts_from is not None:
            conditions.append(Booking.starts_at >= starts_from)
        if starts_to is not None:
            conditions.append(Booking.starts_at < starts_to)

        total = await self._session.scalar(
            select(func.count()).select_from(Booking).where(*conditions)
        )
        column = Booking.created_at if sort_field == "created_at" else Booking.starts_at
        order = column.desc() if descending else column.asc()
        secondary = Booking.id.desc() if descending else Booking.id.asc()
        result = await self._session.execute(
            select(Booking)
            .where(*conditions)
            .order_by(order, secondary)
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all()), int(total or 0)

    async def list_active_for_resource_between(
        self, resource_id: int, starts_at: datetime, ends_at: datetime
    ) -> list[Booking]:
        result = await self._session.execute(
            select(Booking)
            .where(
                Booking.resource_id == resource_id,
                Booking.status.in_(ACTIVE_STATUSES),
                Booking.starts_at < ends_at,
                Booking.ends_at > starts_at,
            )
            .order_by(Booking.starts_at)
        )
        return list(result.scalars().all())

    async def expire_pending(self, created_before: datetime) -> int:
        result = await self._session.execute(
            select(Booking).where(
                Booking.status == "pending", Booking.created_at < created_before
            )
        )
        expired = list(result.scalars().all())
        for booking in expired:
            booking.status = "cancelled"
        return len(expired)


class IdempotencyRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, user_id: int, key: str) -> IdempotencyKey | None:
        result = await self._session.execute(
            select(IdempotencyKey).where(
                IdempotencyKey.user_id == user_id, IdempotencyKey.key == key
            )
        )
        return result.scalar_one_or_none()

    async def add(self, record: IdempotencyKey) -> IdempotencyKey:
        self._session.add(record)
        await self._session.flush()
        return record
