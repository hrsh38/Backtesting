"""Authentication routes."""

from fastapi import APIRouter, HTTPException, status

from backend.config import get_settings
from backend.schemas.auth import LoginRequest, TokenResponse
from backend.security import create_access_token, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest) -> TokenResponse:
    """Validate the single user's credentials and return a JWT."""
    valid = (
        body.username == settings.app_username
        and bool(settings.app_password_hash)
        and verify_password(body.password, settings.app_password_hash)
    )
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )
    token = create_access_token(subject=body.username)
    return TokenResponse(access_token=token)
