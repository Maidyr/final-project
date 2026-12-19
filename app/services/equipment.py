from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import EquipmentLockedError, EquipmentUnknownError, ResourceNotFoundError
from app.repositories.resources import ResourceRepository
from app.schemas import (
    EquipmentCatalogResponse,
    EquipmentResponse,
    Pagination,
    ResourceList,
    ResourceOut,
)

EQUIPMENT_CATALOG = ("board", "projector", "video_conference")


class EquipmentService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._resources = ResourceRepository(session)

    async def catalog(self) -> EquipmentCatalogResponse:
        return EquipmentCatalogResponse(equipment=list(EQUIPMENT_CATALOG))

    async def get_for_resource(self, resource_id: int) -> EquipmentResponse:
        resource = await self._resources.get(resource_id)
        if resource is None:
            raise ResourceNotFoundError()
        names = await self._resources.get_equipment(resource_id)
        return EquipmentResponse(resource_id=resource_id, equipment=names)

    def _validate_names(self, names: list[str]) -> list[str]:
        normalized = sorted({name.strip().lower() for name in names if name.strip()})
        unknown = [name for name in normalized if name not in EQUIPMENT_CATALOG]
        if unknown:
            raise EquipmentUnknownError(
                details=[
                    {
                        "field": "equipment",
                        "issue": "enum",
                        "message": f"Неизвестное оборудование: {', '.join(unknown)}",
                    }
                ]
            )
        return normalized

    async def set_for_resource(
        self, resource_id: int, names: list[str]
    ) -> EquipmentResponse:
        normalized = self._validate_names(names)
        async with self._session.begin():
            resource = await self._resources.get(resource_id)
            if resource is None:
                raise ResourceNotFoundError()
            if await self._resources.active_booking_count(resource_id) > 0:
                raise EquipmentLockedError(
                    details=[
                        {
                            "field": "resource_id",
                            "issue": "business_rule",
                            "message": "У переговорки есть активные брони",
                        }
                    ]
                )
            await self._resources.set_equipment(resource_id, normalized)
        return EquipmentResponse(resource_id=resource_id, equipment=normalized)

    async def list_resources_by_equipment(
        self, name: str, limit: int, offset: int
    ) -> ResourceList:
        normalized = name.strip().lower()
        if normalized not in EQUIPMENT_CATALOG:
            raise EquipmentUnknownError(
                details=[
                    {
                        "field": "equipment",
                        "issue": "enum",
                        "message": f"Неизвестное оборудование: {name}",
                    }
                ]
            )
        applied_limit = min(limit, 100)
        items, total = await self._resources.list_by_equipment(
            normalized, limit=applied_limit, offset=offset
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
