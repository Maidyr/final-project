from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Resource, ResourceEquipment


class ResourceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, resource: Resource) -> Resource:
        self._session.add(resource)
        await self._session.flush()
        await self._session.refresh(resource)
        return resource

    async def get(self, resource_id: int) -> Resource | None:
        return await self._session.get(Resource, resource_id)

    async def list(
        self, *, limit: int, offset: int, is_active: bool | None
    ) -> tuple[list[Resource], int]:
        condition = []
        if is_active is not None:
            condition.append(Resource.is_active == is_active)
        total = await self._session.scalar(
            select(func.count()).select_from(Resource).where(*condition)
        )
        result = await self._session.execute(
            select(Resource)
            .where(*condition)
            .order_by(Resource.id)
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all()), int(total or 0)

    async def active_booking_count(self, resource_id: int) -> int:
        from app.models import Booking

        total = await self._session.scalar(
            select(func.count())
            .select_from(Booking)
            .where(
                Booking.resource_id == resource_id,
                Booking.status.in_(("pending", "confirmed")),
            )
        )
        return int(total or 0)

    async def get_equipment(self, resource_id: int) -> list[str]:
        result = await self._session.execute(
            select(ResourceEquipment.equipment)
            .where(ResourceEquipment.resource_id == resource_id)
            .order_by(ResourceEquipment.equipment)
        )
        return list(result.scalars().all())

    async def set_equipment(self, resource_id: int, names: list[str]) -> None:
        existing = await self._session.execute(
            select(ResourceEquipment).where(ResourceEquipment.resource_id == resource_id)
        )
        for row in existing.scalars().all():
            await self._session.delete(row)
        await self._session.flush()
        for name in names:
            self._session.add(ResourceEquipment(resource_id=resource_id, equipment=name))
        await self._session.flush()

    async def list_by_equipment(
        self, equipment: str, *, limit: int, offset: int
    ) -> tuple[list[Resource], int]:
        join_condition = ResourceEquipment.resource_id == Resource.id
        filter_condition = ResourceEquipment.equipment == equipment
        total = await self._session.scalar(
            select(func.count())
            .select_from(Resource)
            .join(ResourceEquipment, join_condition)
            .where(filter_condition)
        )
        result = await self._session.execute(
            select(Resource)
            .join(ResourceEquipment, join_condition)
            .where(filter_condition)
            .order_by(Resource.id)
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().unique().all()), int(total or 0)
