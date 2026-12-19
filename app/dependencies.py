from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass

from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.calendar import CalendarClient
from app.db import SessionLocal
from app.errors import ForbiddenError, UnauthorizedError
from app.security import decode_token
from app.services.auth import AuthService
from app.services.bookings import BookingService
from app.services.equipment import EquipmentService
from app.services.resources import ResourceService
from app.settings import Settings, get_settings


@dataclass
class CurrentUser:
    id: int
    username: str
    role: str


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


async def get_current_user(
    authorization: str | None = Header(default=None),
) -> CurrentUser:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise UnauthorizedError()
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise UnauthorizedError()
    payload = decode_token(token)
    try:
        return CurrentUser(
            id=int(payload["sub"]),
            username=str(payload["username"]),
            role=str(payload["role"]),
        )
    except (KeyError, TypeError, ValueError) as error:
        raise UnauthorizedError() from error


async def require_admin(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if user.role != "admin":
        raise ForbiddenError("Операция доступна только администратору")
    return user


def get_calendar_client(request: Request) -> CalendarClient:
    return request.app.state.calendar_client


def get_auth_service(session: AsyncSession = Depends(get_session)) -> AuthService:
    return AuthService(session)


def get_resource_service(session: AsyncSession = Depends(get_session)) -> ResourceService:
    return ResourceService(session)


def get_equipment_service(session: AsyncSession = Depends(get_session)) -> EquipmentService:
    return EquipmentService(session)


def get_booking_service(
    session: AsyncSession = Depends(get_session),
    calendar: CalendarClient = Depends(get_calendar_client),
    settings: Settings = Depends(get_settings),
) -> BookingService:
    return BookingService(session, calendar, settings)
