import asyncio
from datetime import datetime, timedelta, timezone

from app.db import SessionLocal
from app.repositories.bookings import BookingRepository
from app.settings import Settings


async def expire_pending_bookings_loop(settings: Settings, interval_seconds: float = 30.0) -> None:
    """Фоновая задача: отменяет неподтверждённые брони старше 15 минут."""
    while True:
        try:
            cutoff = datetime.now(timezone.utc) - timedelta(
                minutes=settings.pending_timeout_minutes
            )
            async with SessionLocal() as session:
                async with session.begin():
                    await BookingRepository(session).expire_pending(cutoff)
        except asyncio.CancelledError:
            raise
        except Exception:
            # Фоновая задача не должна падать навсегда из-за временной ошибки БД.
            pass
        await asyncio.sleep(interval_seconds)
