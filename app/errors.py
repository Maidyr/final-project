"""Доменные исключения и их HTTP-параметры.

В сервисах и репозиториях используются только эти исключения;
перевод в HTTP-коды выполняется в одном месте в main.py.
"""

from typing import Any


class DomainError(Exception):
    status_code = 400
    code = "INVALID_REQUEST"
    message = "Некорректный запрос"

    def __init__(self, message: str | None = None, *, details: list[dict[str, Any]] | None = None) -> None:
        if message is not None:
            self.message = message
        self.details = details or []
        super().__init__(self.message)


class UnauthorizedError(DomainError):
    status_code = 401
    code = "UNAUTHORIZED"
    message = "Требуется аутентификация"


class ForbiddenError(DomainError):
    status_code = 403
    code = "FORBIDDEN"
    message = "Операция доступна только владельцу брони"


class NotFoundError(DomainError):
    status_code = 404
    code = "NOT_FOUND"
    message = "Ресурс не найден"


class ResourceNotFoundError(NotFoundError):
    message = "Переговорка не найдена"


class BookingNotFoundError(NotFoundError):
    message = "Бронь не найдена"


class ValidationDomainError(DomainError):
    status_code = 422
    code = "VALIDATION_ERROR"
    message = "Некорректные данные запроса"


class InvalidRequestError(DomainError):
    status_code = 400
    code = "INVALID_REQUEST"
    message = "Некорректный запрос"


class ConflictError(DomainError):
    status_code = 409
    code = "CONFLICT"
    message = "Конфликт состояния"


class BookingError(ConflictError):
    """Базовый класс конфликтов, связанных с бронированием."""

    code = "BOOKING_CONFLICT"


class SlotTakenError(BookingError):
    code = "SLOT_TAKEN"
    message = "Это время уже занято"


class BookingLimitReachedError(BookingError):
    code = "BOOKING_LIMIT_REACHED"
    message = "У пользователя уже 5 активных броней"


class ResourceInactiveError(BookingError):
    code = "RESOURCE_INACTIVE"
    message = "Переговорка неактивна"


class NonWorkingDayError(ValidationDomainError):
    code = "NON_WORKING_DAY"
    message = "Бронирование доступно только в рабочий день"


class InvalidStateError(BookingError):
    code = "INVALID_STATE"
    message = "Недопустимый переход состояния брони"


class IdempotencyMismatchError(ConflictError):
    code = "IDEMPOTENCY_MISMATCH"
    message = "Тот же Idempotency-Key использован с другим телом запроса"


class EquipmentLockedError(ConflictError):
    code = "RESOURCE_EQUIPMENT_LOCKED"
    message = "Нельзя изменить оборудование переговорки с активными бронями"


class EquipmentUnknownError(ValidationDomainError):
    code = "UNKNOWN_EQUIPMENT"
    message = "Неизвестный тип оборудования"


class BookingPolicyConflictError(BookingError):
    pass
