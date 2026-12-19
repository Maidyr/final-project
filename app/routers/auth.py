from __future__ import annotations

from fastapi import APIRouter, Depends

from app.dependencies import get_auth_service
from app.schemas import TokenRequest, TokenResponse
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/token", response_model=TokenResponse, operation_id="issueToken")
async def issue_token(
    payload: TokenRequest, service: AuthService = Depends(get_auth_service)
) -> TokenResponse:
    token = await service.authenticate(payload.username, payload.password)
    return TokenResponse(access_token=token, token_type="bearer")
