from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.calendar import CalendarClient
from app.errors import (
    BookingLimitReachedError,
    BookingNotFoundError,
    ForbiddenError,
    IdempotencyMismatchError,
    InvalidRequestError,
    InvalidStateError,
    NonWorkingDayError,
    ResourceInactiveError,
    ResourceNotFoundError,
    SlotTakenError,
    UnauthorizedError,
    ValidationDomainError,
)
from app.models import Booking, IdempotencyKey
from app.repositories.bookings import BookingRepository, IdempotencyRepository
from app.repositories.resources import ResourceRepository
from app.repositories.users import UserRepository
from app.schemas import (
    MSK,
    BookingList,
    BookingOut,
    CreateBookingRequest,
    Pagination,
)
from app.settings import Settings

MIN_DURATION = timedelta(minutes=15)
MAX_DURATION = timedelta(hours=8)
MAX_ACTIVE_BOOKINGS = 5
ALLOWED_STATUSES = ("pending", "confirmed", "cancelled")
SORT_FIELDS = ("starts_at", "created_at")


def _detail(field: str, issue: str, message: str) -> dict[str, str]:
    return {"field": field, "issue": issue, "message": message}


class BookingService:
    def __init__(
        self,
        session: AsyncSession,
        calendar: CalendarClient | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._session = session
        self._bookings = BookingRepository(session)
        self._idempotency = IdempotencyRepository(session)
        self._resources = ResourceRepository(session)
        self._users = UserRepository(session)
        self._calendar = calendar
        self._settings = settings or Settings()

    def _validate_times(self, payload: CreateBookingRequest) -> tuple[datetime, datetime]:
        starts = payload.starts_at
        ends = payload.ends_at
        if starts.tzinfo is None or ends.tzinfo is None:
            raise ValidationDomainError(
                details=[_detail("starts_at", "format", "Нужны даты со смещением часового пояса")]
            )
        try:
            starts_msk = starts.astimezone(MSK)
        except (OverflowError, OSError, ValueError) as error:
            raise ValidationDomainError(
                details=[_detail("starts_at", "format", "Дата вне допустимого диапазона")]
            ) from error
        details: list[dict[str, str]] = []
        if ends <= starts:
            details.append(_detail("ends_at", "business_rule", "Конец должен быть позже начала"))
        else:
            duration = ends - starts
            if duration < MIN_DURATION:
                details.append(_detail("ends_at", "business_rule", "Минимальная длительность — 15 минут"))
            if duration > MAX_DURATION:
                details.append(_detail("ends_at", "business_rule", "Максимальная длительность — 8 часов"))
        if (
            starts_msk.minute % 15 != 0
            or starts_msk.second != 0
            or starts_msk.microsecond != 0
        ):
            details.append(
                _detail("starts_at", "business_rule", "Начало должно быть кратно 15 минутам")
            )
        if starts <= datetime.now(timezone.utc):
            details.append(_detail("starts_at", "business_rule", "Бронировать можно только будущее время"))
        if details:
            raise ValidationDomainError(details=details)
        return starts, ends

    async def create(
        self,
        user_id: int,
        payload: CreateBookingRequest,
        idem_key: str | None,
    ) -> Booking:
        if idem_key is None or not idem_key.strip():
            raise InvalidRequestError(
                "Заголовок Idempotency-Key обязателен",
                details=[_detail("Idempotency-Key", "required", "Заголовок обязателен")],
            )
        idem_key = idem_key.strip()
        if len(idem_key) > 64:
            raise InvalidRequestError(
                "Слишком длинный Idempotency-Key",
                details=[_detail("Idempotency-Key", "max_length", "Не длиннее 64 символов")],
            )
        if "\x00" in idem_key:
            raise InvalidRequestError(
                "Недопустимый Idempotency-Key",
                details=[_detail("Idempotency-Key", "format", "Запрещены нулевые символы")],
            )
        canonical = json.dumps(payload.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
        request_hash = hashlib.sha256(canonical.encode()).hexdigest()

        existing = await self._idempotency.get(user_id, idem_key)
        if existing is not None:
            if existing.request_hash != request_hash:
                raise IdempotencyMismatchError()
            booking = await self._bookings.get(existing.booking_id)
            if booking is None:
                raise BookingNotFoundError()
            return booking
        await self._session.rollback()

        starts, ends = self._validate_times(payload)
        if self._calendar is not None:
            starts_msk = starts.astimezone(MSK)
            working, stale = await self._calendar.is_working_day(starts_msk.date())
            if not working:
                raise NonWorkingDayError(
                    details=[_detail("starts_at", "business_rule", "Выбранный день — нерабочий")]
                )
        else:
            stale = False

        try:
            async with self._session.begin():
                existing = await self._idempotency.get(user_id, idem_key)
                if existing is not None:
                    if existing.request_hash != request_hash:
                        raise IdempotencyMismatchError()
                    booking = await self._bookings.get(existing.booking_id)
                    if booking is None:
                        raise BookingNotFoundError()
                    return booking

                # Блокируем строку пользователя, чтобы проверка лимита и вставка
                # брони были атомарны для всех одновременных запросов.
                user = await self._users.get_for_update(user_id)
                if user is None:
                    raise UnauthorizedError()
                resource = await self._resources.get(payload.resource_id)
                if resource is None:
                    raise ResourceNotFoundError()
                if not resource.is_active:
                    raise ResourceInactiveError()
                if await self._bookings.count_active_for_user(user_id) >= MAX_ACTIVE_BOOKINGS:
                    raise BookingLimitReachedError()
                if await self._bookings.has_overlap(payload.resource_id, starts, ends):
                    raise SlotTakenError()

                booking = Booking(
                    resource_id=payload.resource_id,
                    user_id=user_id,
                    starts_at=starts,
                    ends_at=ends,
                    status="pending",
                    comment=payload.comment,
                    calendar_data_stale=stale,
                )
                await self._bookings.add(booking)
                await self._idempotency.add(
                    IdempotencyKey(
                        user_id=user_id,
                        key=idem_key,
                        request_hash=request_hash,
                        booking_id=booking.id,
                    )
                )
                return booking
        except IntegrityError as error:
            message = str(getattr(error, "orig", error))
            if "bookings_no_overlap" in message:
                raise SlotTakenError() from error
            if "uq_idempotency_user_key" in message:
                existing = await self._idempotency.get(user_id, idem_key)
                if existing is not None:
                    if existing.request_hash != request_hash:
                        raise IdempotencyMismatchError() from error
                    booking = await self._bookings.get(existing.booking_id)
                    if booking is None:
                        raise BookingNotFoundError() from error
                    return booking
            raise

    async def get(self, user_id: int, booking_id: int) -> Booking:
        booking = await self._bookings.get(booking_id)
        if booking is None:
            raise BookingNotFoundError()
        if booking.user_id != user_id:
            raise ForbiddenError()
        return booking

    async def list(
        self,
        user_id: int,
        *,
        limit: int,
        offset: int,
        resource_id: int | None,
        status: str | None,
        starts_from: datetime | None,
        starts_to: datetime | None,
        sort: str,
    ) -> BookingList:
        if status is not None and status not in ALLOWED_STATUSES:
            raise InvalidRequestError(
                "Недопустимое значение параметра status",
                details=[_detail("status", "enum", "Допустимы pending, confirmed, cancelled")],
            )
        field = sort
        descending = False
        if field.startswith("-"):
            descending = True
            field = field[1:]
        if field not in SORT_FIELDS:
            raise InvalidRequestError(
                "Недопустимое значение параметра sort",
                details=[_detail("sort", "enum", "Допустимы starts_at, created_at и знак минус")],
            )
        applied_limit = min(limit, 100)
        items, total = await self._bookings.list(
            user_id=user_id,
            limit=applied_limit,
            offset=offset,
            resource_id=resource_id,
            status=status,
            starts_from=starts_from,
            starts_to=starts_to,
            sort_field=field,
            descending=descending,
        )
        return BookingList(
            data=[BookingOut.model_validate(item) for item in items],
            pagination=Pagination(
                total=total,
                limit=applied_limit,
                offset=offset,
                has_more=offset + len(items) < total,
            ),
        )

    async def confirm(self, user_id: int, booking_id: int) -> Booking:
        expired = False
        async with self._session.begin():
            booking = await self._bookings.get(booking_id)
            if booking is None:
                raise BookingNotFoundError()
            if booking.user_id != user_id:
                raise ForbiddenError()
            if booking.status != "pending":
                raise InvalidStateError(
                    "Подтвердить можно только бронь в статусе pending",
                    details=[_detail("status", "business_rule", f"Текущий статус: {booking.status}")],
                )
            now = datetime.now(timezone.utc)
            deadline = booking.created_at + timedelta(
                minutes=self._settings.pending_timeout_minutes
            )
            if now >= deadline:
                # Не ждём фоновую задачу: фиксируем отмену и сообщаем клиенту.
                booking.status = "cancelled"
                await self._session.flush()
                expired = True
            else:
                booking.status = "confirmed"
                await self._session.flush()
                return booking
        if expired:
            raise InvalidStateError(
                "Бронь истекла и была отменена",
                details=[_detail("status", "business_rule", "Время на подтверждение истекло")],
            )
        raise InvalidStateError("Не удалось подтвердить бронь")

    async def cancel(self, user_id: int, booking_id: int) -> Booking:
        async with self._session.begin():
            booking = await self._bookings.get(booking_id)
            if booking is None:
                raise BookingNotFoundError()
            if booking.user_id != user_id:
                raise ForbiddenError()
            if booking.status == "cancelled":
                raise InvalidStateError(
                    "Бронь уже отменена",
                    details=[_detail("status", "business_rule", "Текущий статус: cancelled")],
                )
            booking.status = "cancelled"
            await self._session.flush()
            return booking
