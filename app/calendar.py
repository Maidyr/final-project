import asyncio
import random
from datetime import date

import httpx

from app.settings import Settings


class CalendarClient:
    """Асинхронный клиент производственного календаря (isdayoff.ru).

    Один экземпляр httpx.AsyncClient создаётся при старте приложения и
    закрывается при остановке. Успешные ответы кешируются по дате.
    При недоступности календаря используется запасное правило пн-пт,
    а признак stale=True возвращается вызывающему коду.
    """

    def __init__(self, client: httpx.AsyncClient, settings: Settings) -> None:
        self._client = client
        self._base_url = settings.calendar_base_url.rstrip("/")
        self._retries = max(1, settings.calendar_retries)
        self._cache: dict[date, bool] = {}

    async def is_working_day(self, day: date) -> tuple[bool, bool]:
        if day in self._cache:
            return self._cache[day], False

        url = f"{self._base_url}/{day.strftime('%Y%m%d')}"
        for attempt in range(self._retries):
            try:
                response = await self._client.get(url)
            except (httpx.TimeoutException, httpx.TransportError):
                if attempt + 1 < self._retries:
                    await self._backoff(attempt)
                    continue
                break

            if response.status_code >= 500:
                if attempt + 1 < self._retries:
                    await self._backoff(attempt)
                    continue
                break
            if 400 <= response.status_code < 500:
                break

            value = response.text.strip()
            if value == "0":
                self._cache[day] = True
                return True, False
            if value == "1":
                self._cache[day] = False
                return False, False
            break

        return day.weekday() < 5, True

    @staticmethod
    async def _backoff(attempt: int) -> None:
        delay = 0.1 * (2 ** attempt) + random.uniform(0, 0.05)
        await asyncio.sleep(delay)
