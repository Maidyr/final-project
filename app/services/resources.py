from __future__ import annotations

from datetime import date, datetime, time, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ResourceNotFoundError, ValidationDomainError
from app.models import Resource
from app.repositories.bookings import BookingRepository
from app.repositories.resources import ResourceRepository
from app.schemas import (
    MSK,
    AvailabilityResponse,
    AvailabilitySlot,
    CreateResourceRequest,
    Pagination,
    ResourceList,
    ResourceOut,
)
from sqlalchemy import select


class ResourceService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._resources = ResourceRepository(session)

    async def create(self, payload: CreateResourceRequest) -> Resource:
        if not payload.name.strip():
            raise ValidationDomainError(
                details=[{"field": "name", "issue": "min_length", "message": "Название не должно быть пустым"}]
            )
        resource = Resource(
            name=payload.name,
            capacity=payload.capacity,
            is_active=payload.is_active,
        )
        async with self._session.begin():
            return await self._resources.add(resource)

    async def list(
        self, limit: int, offset: int, is_active: bool | None
    ) -> ResourceList:
        applied_limit = min(limit, 100)
        items, total = await self._resources.list(
            limit=applied_limit, offset=offset, is_active=is_active
        )
        return ResourceList(
            data=[ResourceOut.model_validate(item) for item in items],
            pagination=Pagination(
                total=total,
                limit=applied_limit,
                offset=offset,
                has_more=offset + len(items) < total,
            ),
        )

    async def get(self, resource_id: int) -> Resource:
        resource = await self._resources.get(resource_id)
        if resource is None:
            raise ResourceNotFoundError()
        return resource

    async def availability(self, resource_id: int, day: date) -> AvailabilityResponse:
        await self.get(resource_id)
        day_start = datetime.combine(day, time.min, tzinfo=MSK)
        day_end = day_start + timedelta(days=1)
        bookings = await BookingRepository(self._session).list_active_for_resource_between(
            resource_id, day_start, day_end
        )
        slots: list[AvailabilitySlot] = []
        cursor = day_start
        for booking in bookings:
            start = max(booking.starts_at.astimezone(MSK), day_start)
            end = min(booking.ends_at.astimezone(MSK), day_end)
            if start > cursor:
                slots.append(AvailabilitySlot(starts_at=cursor, ends_at=start))
            if end > cursor:
                cursor = end
        if cursor < day_end:
            slots.append(AvailabilitySlot(starts_at=cursor, ends_at=day_end))
        return AvailabilityResponse(
            resource_id=resource_id, date=day.isoformat(), slots=slots
        )
