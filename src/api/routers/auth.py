"""
Authentication endpoints.
  POST /api/auth/login  → JWT access token
"""
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm

from src.api.schemas.admin import TokenResponse
from src.core.config import settings
from src.core.security import create_access_token

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
async def login(
    form: OAuth2PasswordRequestForm = Depends(),
) -> TokenResponse:
    """
    Admin login.  Credentials come from .env (ADMIN_USERNAME / ADMIN_PASSWORD).
    Returns a JWT bearer token valid for JWT_EXPIRE_MINUTES minutes.
    """
    if (
        form.username != settings.admin_username
        or form.password != settings.admin_password
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(subject=form.username)
    return TokenResponse(access_token=token)
