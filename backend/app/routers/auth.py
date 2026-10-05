"""Registration, login and profile endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from ..core.config import settings
from ..core.security import (
    create_access_token,
    get_current_user_id,
    hash_password,
    verify_password,
)
from ..db.mongo import Database, get_database
from ..db.repositories import UserRepository
from ..schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UpdateProfileRequest,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["authentication"])


def _to_user_response(document: dict) -> UserResponse:
    """Strip the password hash before anything leaves the server."""
    return UserResponse(
        id=document["id"],
        email=document["email"],
        full_name=document["full_name"],
        farm_location=document.get("farm_location"),
        preferred_crops=document.get("preferred_crops", []),
        created_at=document.get("created_at"),
        last_login_at=document.get("last_login_at"),
    )


def _issue_token(document: dict) -> TokenResponse:
    claims = {"email": document["email"], "ver": int(document.get("token_version", 0))}
    return TokenResponse(
        access_token=create_access_token(document["id"], claims),
        expires_in_minutes=settings.access_token_expire_minutes,
        user=_to_user_response(document),
    )


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an account",
)
async def register(payload: RegisterRequest, database: Database = Depends(get_database)) -> TokenResponse:
    users = UserRepository(database)

    if await users.get_by_email(payload.email):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists. Try signing in instead.",
        )

    try:
        password_hash = hash_password(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    document = await users.create(
        email=payload.email,
        password_hash=password_hash,
        full_name=payload.full_name,
        farm_location=payload.farm_location,
        preferred_crops=payload.preferred_crops,
    )

    return _issue_token(document)


@router.post("/login", response_model=TokenResponse, summary="Sign in")
async def login(payload: LoginRequest, database: Database = Depends(get_database)) -> TokenResponse:
    users = UserRepository(database)
    document = await users.get_by_email(payload.email)

    # Same message for "no such user" and "wrong password" so the endpoint
    # cannot be used to discover which emails are registered.
    invalid = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Incorrect email or password.",
    )
    if document is None or not verify_password(payload.password, document.get("password_hash", "")):
        raise invalid
    if not document.get("is_active", True):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is disabled.")

    await users.touch_login(document["id"])
    return _issue_token(document)


@router.get("/me", response_model=UserResponse, summary="Current user profile")
async def me(
    user_id: str = Depends(get_current_user_id),
    database: Database = Depends(get_database),
) -> UserResponse:
    document = await UserRepository(database).get_by_id(user_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return _to_user_response(document)


@router.patch("/me", response_model=UserResponse, summary="Update profile")
async def update_me(
    payload: UpdateProfileRequest,
    user_id: str = Depends(get_current_user_id),
    database: Database = Depends(get_database),
) -> UserResponse:
    document = await UserRepository(database).update_profile(user_id, payload.model_dump(exclude_unset=True))
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return _to_user_response(document)


@router.post("/change-password", response_model=TokenResponse, summary="Change password")
async def change_password(
    payload: ChangePasswordRequest,
    user_id: str = Depends(get_current_user_id),
    database: Database = Depends(get_database),
) -> TokenResponse:
    """Signs out every other session; the response carries a fresh token for this one."""
    users = UserRepository(database)
    document = await users.get_by_id(user_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    # 400, not 401: a mistyped password must not look like an expired session.
    if not verify_password(payload.current_password, document.get("password_hash", "")):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Your current password is incorrect.")
    if payload.new_password == payload.current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Choose a new password that is different from the current one.",
        )

    try:
        password_hash = hash_password(payload.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    await users.set_password(user_id, password_hash, int(document.get("token_version", 0)) + 1)
    return _issue_token(await users.get_by_id(user_id))
