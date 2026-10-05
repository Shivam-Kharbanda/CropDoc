"""Password hashing and JWT issuing/verification.

``bcrypt`` is used directly rather than through passlib: recent bcrypt releases
broke passlib's version detection, and the direct API is simpler anyway.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ..db.mongo import Database, get_database
from ..db.repositories import UserRepository
from .config import settings

#: bcrypt silently truncates at 72 bytes; reject longer passwords explicitly
#: instead of letting two different passwords hash to the same value.
MAX_PASSWORD_BYTES = 72

bearer_scheme = HTTPBearer(auto_error=False)


# --------------------------------------------------------------------------------------
# Passwords
# --------------------------------------------------------------------------------------
def hash_password(password: str) -> str:
    """Hash a plaintext password with a per-password random salt."""
    encoded = password.encode("utf-8")
    if len(encoded) > MAX_PASSWORD_BYTES:
        raise ValueError(f"Password must be at most {MAX_PASSWORD_BYTES} bytes long.")
    return bcrypt.hashpw(encoded, bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    """Constant-time comparison of a candidate password against its hash."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


# --------------------------------------------------------------------------------------
# Tokens
# --------------------------------------------------------------------------------------
def create_access_token(subject: str, extra_claims: Optional[Dict[str, Any]] = None) -> str:
    """Issue a signed JWT for ``subject`` (the user id)."""
    now = datetime.now(timezone.utc)
    payload: Dict[str, Any] = {
        "sub": str(subject),
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
        "type": "access",
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> Dict[str, Any]:
    """Verify signature and expiry, returning the claims."""
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


# --------------------------------------------------------------------------------------
# FastAPI dependencies
# --------------------------------------------------------------------------------------
async def _session_user_id(claims: Dict[str, Any], database: Database) -> Optional[str]:
    """The user id behind valid claims, or None if the account is gone, disabled or
    the token predates a password change (its ``ver`` no longer matches)."""
    subject = claims.get("sub")
    if not subject:
        return None
    user = await UserRepository(database).get_by_id(str(subject))
    if user is None or not user.get("is_active", True):
        return None
    if int(claims.get("ver", 0)) != int(user.get("token_version", 0)):
        return None
    return str(subject)


async def get_current_user_id(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    database: Database = Depends(get_database),
) -> str:
    """Require a valid bearer token; returns the user id."""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    claims = decode_access_token(credentials.credentials)
    user_id = await _session_user_id(claims, database)
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session is no longer valid. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user_id


async def get_optional_user_id(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    database: Database = Depends(get_database),
) -> Optional[str]:
    """Identify the caller when a token is present, but allow anonymous use.

    Detection is deliberately usable without an account - a farmer should be
    able to try the tool before signing up. History and dashboards then only
    include the scans made while signed in.
    """
    if credentials is None:
        return None
    try:
        claims = decode_access_token(credentials.credentials)
    except HTTPException:
        return None
    return await _session_user_id(claims, database)
