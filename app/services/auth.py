from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import UnauthorizedError
from app.repositories.users import UserRepository
from app.security import DUMMY_PASSWORD_HASH, issue_token, verify_password


class AuthService:
    def __init__(self, session: AsyncSession) -> None:
        self._users = UserRepository(session)

    async def authenticate(self, username: str, password: str) -> str:
        user = await self._users.get_by_username(username)
        if user is None:
            verify_password(password, DUMMY_PASSWORD_HASH)
            raise UnauthorizedError("Неверный логин или пароль")
        if not verify_password(password, user.password_hash):
            raise UnauthorizedError("Неверный логин или пароль")
        return issue_token(user.id, user.username, user.role)
