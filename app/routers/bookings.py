from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Header, Path, Query, Response, status

from app.dependencies import CurrentUser, get_booking_service, get_current_user
from app.schemas import BookingList, BookingOut, CreateBookingRequest
from app.services.bookings import BookingService

router = APIRouter(prefix="/bookings", tags=["bookings"])


@router.get("", response_model=BookingList, operation_id="listBookings")
async def list_bookings(
    limit: int = Query(20, ge=1),
    offset: int = Query(0, ge=0),
    resource_id: int | None = Query(None, ge=1),
    status_filter: str | None = Query(None, alias="status"),
    from_filter: datetime | None = Query(None, alias="from"),
    to_filter: datetime | None = Query(None, alias="to"),
    sort: str = Query("starts_at"),
    service: BookingService = Depends(get_booking_service),
    user: CurrentUser = Depends(get_current_user),
) -> BookingList:
    return await service.list(
        user.id,
        limit=limit,
        offset=offset,
        resource_id=resource_id,
        status=status_filter,
        starts_from=from_filter,
        starts_to=to_filter,
        sort=sort,
    )


@router.post(
    "",
    response_model=BookingOut,
    status_code=status.HTTP_201_CREATED,
    operation_id="createBooking",
)
async def create_booking(
    payload: CreateBookingRequest,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    service: BookingService = Depends(get_booking_service),
    user: CurrentUser = Depends(get_current_user),
) -> BookingOut:
    booking = await service.create(user.id, payload, idempotency_key)
    response.headers["Location"] = f"/api/v1/bookings/{booking.id}"
    return BookingOut.model_validate(booking)


@router.get("/{booking_id}", response_model=BookingOut, operation_id="getBooking")
async def get_booking(
    booking_id: int = Path(ge=1),
    service: BookingService = Depends(get_booking_service),
    user: CurrentUser = Depends(get_current_user),
) -> BookingOut:
    booking = await service.get(user.id, booking_id)
    return BookingOut.model_validate(booking)


@router.post("/{booking_id}/confirm", response_model=BookingOut, operation_id="confirmBooking")
async def confirm_booking(
    booking_id: int = Path(ge=1),
    service: BookingService = Depends(get_booking_service),
    user: CurrentUser = Depends(get_current_user),
) -> BookingOut:
    booking = await service.confirm(user.id, booking_id)
    return BookingOut.model_validate(booking)


@router.post("/{booking_id}/cancel", response_model=BookingOut, operation_id="cancelBooking")
async def cancel_booking(
    booking_id: int = Path(ge=1),
    service: BookingService = Depends(get_booking_service),
    user: CurrentUser = Depends(get_current_user),
) -> BookingOut:
    booking = await service.cancel(user.id, booking_id)
    return BookingOut.model_validate(booking)
