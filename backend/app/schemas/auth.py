"""Request/response models for authentication and user profiles."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator


def check_password_strength(value: str) -> str:
    """Shared rule: at least one letter and one digit, at most 72 bytes."""
    # bcrypt truncates beyond 72 bytes, so an over-long password would
    # silently collide with its own prefix.
    if len(value.encode("utf-8")) > 72:
        raise ValueError("Password must be at most 72 bytes long.")
    if not any(character.isalpha() for character in value):
        raise ValueError("Password must contain at least one letter.")
    if not any(character.isdigit() for character in value):
        raise ValueError("Password must contain at least one digit.")
    return value


def clean_crops(value: Optional[List[str]]) -> Optional[List[str]]:
    """Trim, drop blanks and de-duplicate while keeping the user's order."""
    if value is None:
        return None
    cleaned: List[str] = []
    for crop in value:
        crop = crop.strip()
        if crop and crop not in cleaned:
            cleaned.append(crop[:60])
    return cleaned


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72, description="At least 8 characters.")
    full_name: str = Field(min_length=2, max_length=100)
    farm_location: Optional[str] = Field(default=None, max_length=200)
    preferred_crops: List[str] = Field(default_factory=list, max_length=20)

    @field_validator("password")
    @classmethod
    def password_strength(cls, value: str) -> str:
        return check_password_strength(value)

    @field_validator("full_name")
    @classmethod
    def name_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Full name cannot be blank.")
        return value.strip()

    @field_validator("preferred_crops")
    @classmethod
    def tidy_crops(cls, value: List[str]) -> List[str]:
        return clean_crops(value) or []


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class UserResponse(BaseModel):
    id: str
    email: EmailStr
    full_name: str
    farm_location: Optional[str] = None
    preferred_crops: List[str] = Field(default_factory=list)
    created_at: Optional[datetime] = None
    last_login_at: Optional[datetime] = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserResponse


class UpdateProfileRequest(BaseModel):
    """Only the fields sent are changed; an empty ``farm_location`` clears it."""

    full_name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    farm_location: Optional[str] = Field(default=None, max_length=200)
    preferred_crops: Optional[List[str]] = Field(default=None, max_length=20)

    @field_validator("full_name")
    @classmethod
    def name_not_blank(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and len(value.strip()) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return value.strip() if value is not None else None

    @field_validator("preferred_crops")
    @classmethod
    def tidy_crops(cls, value: Optional[List[str]]) -> Optional[List[str]]:
        return clean_crops(value)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=8, max_length=72, description="At least 8 characters.")

    @field_validator("new_password")
    @classmethod
    def password_strength(cls, value: str) -> str:
        return check_password_strength(value)
