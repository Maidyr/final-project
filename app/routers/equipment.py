from __future__ import annotations

from fastapi import APIRouter, Depends, Path, Query

from app.dependencies import CurrentUser, get_current_user, get_equipment_service, require_admin
from app.schemas import (
    EquipmentCatalogResponse,
    EquipmentResponse,
    EquipmentUpdateRequest,
    ResourceList,
)
from app.services.equipment import EquipmentService

equipment_router = APIRouter(prefix="/equipment", tags=["equipment"])
resource_equipment_router = APIRouter(prefix="/resources", tags=["equipment"])


@equipment_router.get("", response_model=EquipmentCatalogResponse, operation_id="listEquipmentCatalog")
async def list_equipment_catalog(
    service: EquipmentService = Depends(get_equipment_service),
    user: CurrentUser = Depends(get_current_user),
) -> EquipmentCatalogResponse:
    return await service.catalog()


@equipment_router.get(
    "/{equipment_name}/resources",
    response_model=ResourceList,
    operation_id="listResourcesByEquipment",
)
async def list_resources_by_equipment(
    equipment_name: str,
    limit: int = Query(20, ge=1),
    offset: int = Query(0, ge=0),
    service: EquipmentService = Depends(get_equipment_service),
    user: CurrentUser = Depends(get_current_user),
) -> ResourceList:
    return await service.list_resources_by_equipment(equipment_name, limit, offset)


@resource_equipment_router.get(
    "/{resource_id}/equipment",
    response_model=EquipmentResponse,
    operation_id="getResourceEquipment",
)
async def get_resource_equipment(
    resource_id: int = Path(ge=1),
    service: EquipmentService = Depends(get_equipment_service),
    user: CurrentUser = Depends(get_current_user),
) -> EquipmentResponse:
    return await service.get_for_resource(resource_id)


@resource_equipment_router.put(
    "/{resource_id}/equipment",
    response_model=EquipmentResponse,
    operation_id="replaceResourceEquipment",
)
async def replace_resource_equipment(
    payload: EquipmentUpdateRequest,
    resource_id: int = Path(ge=1),
    service: EquipmentService = Depends(get_equipment_service),
    admin: CurrentUser = Depends(require_admin),
) -> EquipmentResponse:
    return await service.set_for_resource(resource_id, payload.equipment)
