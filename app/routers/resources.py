from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Path, Query, Response, status

from app.dependencies import (
    CurrentUser,
    get_current_user,
    get_resource_service,
    require_admin,
)
from app.schemas import (
    AvailabilityResponse,
    CreateResourceRequest,
    ResourceList,
    ResourceOut,
)
from app.services.resources import ResourceService

router = APIRouter(prefix="/resources", tags=["resources"])


@router.get("", response_model=ResourceList, operation_id="listResources")
async def list_resources(
    limit: int = Query(20, ge=1),
    offset: int = Query(0, ge=0),
    is_active: bool | None = Query(None),
    service: ResourceService = Depends(get_resource_service),
    user: CurrentUser = Depends(get_current_user),
) -> ResourceList:
    return await service.list(limit, offset, is_active)


@router.post(
    "",
    response_model=ResourceOut,
    status_code=status.HTTP_201_CREATED,
    operation_id="createResource",
)
async def create_resource(
    payload: CreateResourceRequest,
    response: Response,
    service: ResourceService = Depends(get_resource_service),
    admin: CurrentUser = Depends(require_admin),
) -> ResourceOut:
    resource = await service.create(payload)
    response.headers["Location"] = f"/api/v1/resources/{resource.id}"
    return ResourceOut.model_validate(resource)


@router.get("/{resource_id}", response_model=ResourceOut, operation_id="getResource")
async def get_resource(
    resource_id: int = Path(ge=1),
    service: ResourceService = Depends(get_resource_service),
    user: CurrentUser = Depends(get_current_user),
) -> ResourceOut:
    resource = await service.get(resource_id)
    return ResourceOut.model_validate(resource)


@router.get(
    "/{resource_id}/availability",
    response_model=AvailabilityResponse,
    operation_id="getResourceAvailability",
)
async def get_resource_availability(
    date_query: date = Query(alias="date"),
    resource_id: int = Path(ge=1),
    service: ResourceService = Depends(get_resource_service),
    user: CurrentUser = Depends(get_current_user),
) -> AvailabilityResponse:
    return await service.availability(resource_id, date_query)
