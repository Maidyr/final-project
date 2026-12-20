from datetime import datetime, timedelta, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

MSK = timezone(timedelta(hours=3))


def _to_msk(value: Any) -> Any:
    if isinstance(value, datetime) and value.tzinfo is not None:
        return value.astimezone(MSK)
    return value


def _no_nul(value: str) -> str:
    if "\x00" in value:
        raise ValueError("Строка не должна содержать нулевой символ")
    return value


class TokenRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("username")
    @classmethod
    def _username_no_nul(cls, value: str) -> str:
        return _no_nul(value)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class CreateResourceRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    capacity: int = Field(ge=1, le=500)
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def _name_no_nul(cls, value: str) -> str:
        return _no_nul(value)


class ResourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    capacity: int
    is_active: bool
    created_at: datetime

    @field_validator("created_at", mode="before")
    @classmethod
    def _msk(cls, value: Any) -> Any:
        return _to_msk(value)


class Pagination(BaseModel):
    total: int
    limit: int
    offset: int
    has_more: bool


class ResourceList(BaseModel):
    data: list[ResourceOut]
    pagination: Pagination


class CreateBookingRequest(BaseModel):
    resource_id: int = Field(ge=1)
    starts_at: datetime
    ends_at: datetime
    comment: str | None = Field(default=None, max_length=500)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def _date_in_supported_range(cls, value: datetime) -> datetime:
        if value.tzinfo is not None:
            try:
                value.astimezone(MSK)
            except (OverflowError, OSError, ValueError) as error:
                raise ValueError("Дата вне допустимого диапазона") from error
        return value

    @field_validator("comment")
    @classmethod
    def _comment_no_nul(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _no_nul(value)


class BookingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    resource_id: int
    user_id: int
    starts_at: datetime
    ends_at: datetime
    status: str
    comment: str | None
    created_at: datetime
    calendar_data_stale: bool = False

    @field_validator("starts_at", "ends_at", "created_at", mode="before")
    @classmethod
    def _msk(cls, value: Any) -> Any:
        return _to_msk(value)


class BookingList(BaseModel):
    data: list[BookingOut]
    pagination: Pagination


class AvailabilitySlot(BaseModel):
    starts_at: datetime
    ends_at: datetime

    @field_validator("starts_at", "ends_at", mode="before")
    @classmethod
    def _msk(cls, value: Any) -> Any:
        return _to_msk(value)


class AvailabilityResponse(BaseModel):
    resource_id: int
    date: str
    slots: list[AvailabilitySlot]


class HealthResponse(BaseModel):
    status: str = "ok"


class EquipmentUpdateRequest(BaseModel):
    equipment: list[str] = Field(max_length=20)


class EquipmentResponse(BaseModel):
    resource_id: int
    equipment: list[str]


class EquipmentCatalogResponse(BaseModel):
    equipment: list[str]


class ErrorDetail(BaseModel):
    field: str
    issue: str
    message: str


class ErrorInfo(BaseModel):
    code: str
    message: str
    details: list[ErrorDetail]
    request_id: str


class ErrorResponse(BaseModel):
    error: ErrorInfo
