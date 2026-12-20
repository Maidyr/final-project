"""Собственные тесты: расширение «оборудование переговорок» и несколько проверок ядра.

Запуск при поднятом docker compose:
    BASE_URL=http://localhost:8000/api/v1 pytest tests/test_own.py -v
Ни один тест не ходит в интернет — только localhost.
"""
from __future__ import annotations

import os
from datetime import datetime, time, timedelta, timezone
from uuid import uuid4

import httpx
import pytest

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000/api/v1")
MSK = timezone(timedelta(hours=3))
USERS = {"alice": "alice-secret", "bob": "bob-secret", "admin": "admin-secret"}

pytestmark = pytest.mark.asyncio


async def _auth_client(username: str) -> tuple[httpx.AsyncClient, str]:
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=20.0) as anon:
        response = await anon.post(
            "/auth/token", json={"username": username, "password": USERS[username]}
        )
        assert response.status_code == 200, response.text
        token = response.json()["access_token"]
    client = httpx.AsyncClient(
        base_url=BASE_URL,
        timeout=20.0,
        headers={"Authorization": f"Bearer {token}"},
    )
    return client, token


def _idem() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid4())}


def _next_working_day() -> datetime:
    day = datetime.now(MSK).date() + timedelta(days=14)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return datetime.combine(day, time(10, 0), tzinfo=MSK)


async def _create_resource(admin: httpx.AsyncClient) -> int:
    response = await admin.post(
        "/resources", json={"name": f"OwnRoom-{uuid4().hex[:8]}", "capacity": 5}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _slot(resource_id: int, hour_offset: int = 0) -> dict:
    starts = _next_working_day() + timedelta(hours=hour_offset)
    return {
        "resource_id": resource_id,
        "starts_at": starts.isoformat(),
        "ends_at": (starts + timedelta(hours=1)).isoformat(),
        "comment": "own test",
    }


async def test_equipment_catalog_lists_types():
    client, _ = await _auth_client("alice")
    async with client:
        response = await client.get("/equipment")
    assert response.status_code == 200
    assert {"projector", "board", "video_conference"} <= set(response.json()["equipment"])


async def test_admin_sets_and_reads_resource_equipment():
    admin, _ = await _auth_client("admin")
    async with admin:
        resource_id = await _create_resource(admin)
        put = await admin.put(
            f"/resources/{resource_id}/equipment",
            json={"equipment": ["projector", "board"]},
        )
        assert put.status_code == 200, put.text
        assert put.json()["equipment"] == ["board", "projector"]

        get = await admin.get(f"/resources/{resource_id}/equipment")
        assert get.status_code == 200
        assert get.json()["equipment"] == ["board", "projector"]


async def test_filter_resources_by_equipment():
    admin, _ = await _auth_client("admin")
    async with admin:
        resource_id = await _create_resource(admin)
        other_id = await _create_resource(admin)
        await admin.put(
            f"/resources/{resource_id}/equipment", json={"equipment": ["projector"]}
        )
        await admin.put(
            f"/resources/{other_id}/equipment", json={"equipment": ["board"]}
        )
        listing = await admin.get("/equipment/projector/resources", params={"limit": 100})
        assert listing.status_code == 200
        ids = {item["id"] for item in listing.json()["data"]}
        assert resource_id in ids
        assert other_id not in ids


async def test_non_admin_cannot_change_equipment():
    admin, _ = await _auth_client("admin")
    alice, _ = await _auth_client("alice")
    async with admin, alice:
        resource_id = await _create_resource(admin)
        response = await alice.put(
            f"/resources/{resource_id}/equipment", json={"equipment": ["board"]}
        )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


async def test_unknown_equipment_is_validation_error():
    admin, _ = await _auth_client("admin")
    async with admin:
        resource_id = await _create_resource(admin)
        response = await admin.put(
            f"/resources/{resource_id}/equipment", json={"equipment": ["teleporter"]}
        )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "UNKNOWN_EQUIPMENT"
    assert response.json()["error"]["details"]


async def test_equipment_change_conflicts_with_active_booking():
    admin, _ = await _auth_client("admin")
    alice, _ = await _auth_client("alice")
    async with admin, alice:
        resource_id = await _create_resource(admin)
        created = await alice.post(
            "/bookings", json=_slot(resource_id), headers=_idem()
        )
        assert created.status_code == 201, created.text
        booking_id = created.json()["id"]
        try:
            blocked = await admin.put(
                f"/resources/{resource_id}/equipment",
                json={"equipment": ["board"]},
            )
            assert blocked.status_code == 409, blocked.text
            assert blocked.json()["error"]["code"] == "RESOURCE_EQUIPMENT_LOCKED"
        finally:
            cancelled = await alice.post(f"/bookings/{booking_id}/cancel")
            assert cancelled.status_code == 200
        allowed = await admin.put(
            f"/resources/{resource_id}/equipment", json={"equipment": ["board"]}
        )
        assert allowed.status_code == 200
        assert allowed.json()["equipment"] == ["board"]


async def test_replacing_equipment_removes_old_values():
    admin, _ = await _auth_client("admin")
    async with admin:
        resource_id = await _create_resource(admin)
        await admin.put(
            f"/resources/{resource_id}/equipment", json={"equipment": ["projector"]}
        )
        replaced = await admin.put(
            f"/resources/{resource_id}/equipment", json={"equipment": ["board"]}
        )
        assert replaced.status_code == 200
        assert replaced.json()["equipment"] == ["board"]


async def test_unknown_equipment_filter_is_rejected():
    alice, _ = await _auth_client("alice")
    async with alice:
        response = await alice.get("/equipment/unknown-type/resources")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "UNKNOWN_EQUIPMENT"


async def test_confirm_confirmed_then_cancel_and_invalid_transition():
    alice, _ = await _auth_client("alice")
    async with alice:
        admin, _ = await _auth_client("admin")
        async with admin:
            resource_id = await _create_resource(admin)
        created = await alice.post("/bookings", json=_slot(resource_id), headers=_idem())
        assert created.status_code == 201, created.text
        booking_id = created.json()["id"]
        confirmed = await alice.post(f"/bookings/{booking_id}/confirm")
        assert confirmed.status_code == 200
        assert confirmed.json()["status"] == "confirmed"
        cancelled = await alice.post(f"/bookings/{booking_id}/cancel")
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "cancelled"
        invalid = await alice.post(f"/bookings/{booking_id}/confirm")
        assert invalid.status_code == 409
        assert invalid.json()["error"]["code"] == "INVALID_STATE"


async def test_user_cannot_read_someone_elses_booking():
    admin, _ = await _auth_client("admin")
    alice, _ = await _auth_client("alice")
    bob, _ = await _auth_client("bob")
    async with admin, alice, bob:
        resource_id = await _create_resource(admin)
        created = await alice.post("/bookings", json=_slot(resource_id), headers=_idem())
        assert created.status_code == 201, created.text
        booking_id = created.json()["id"]
        try:
            foreign = await bob.get(f"/bookings/{booking_id}")
            assert foreign.status_code == 403
            assert foreign.json()["error"]["code"] == "FORBIDDEN"
        finally:
            await alice.post(f"/bookings/{booking_id}/cancel")


async def test_bad_dates_and_nul_bytes_return_422():
    admin, _ = await _auth_client("admin")
    alice, _ = await _auth_client("alice")
    async with admin, alice:
        resource_id = await _create_resource(admin)
        extreme = {
            "resource_id": resource_id,
            "starts_at": "9999-12-31T23:00:00Z",
            "ends_at": "9999-12-31T23:30:00Z",
        }
        response = await alice.post("/bookings", json=extreme, headers=_idem())
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"

        with_nul = _slot(resource_id)
        with_nul["comment"] = "bad\x00comment"
        response = await alice.post("/bookings", json=with_nul, headers=_idem())
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_long_request_id_is_not_echoed():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=20.0) as client:
        response = await client.get("/health", headers={"X-Request-ID": "A" * 20000})
    assert response.status_code == 200
    assert len(response.headers["X-Request-ID"]) <= 128
