"""Upload validation and on-disk storage of scanned leaf images."""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Tuple

from fastapi import HTTPException, UploadFile, status

from ..core.config import settings

logger = logging.getLogger("cropdoc.storage")

#: Magic-number signatures, so a renamed .exe cannot masquerade as a JPEG.
MAGIC_NUMBERS = {
    b"\xff\xd8\xff": "image/jpeg",
    b"\x89PNG\r\n\x1a\n": "image/png",
    b"BM": "image/bmp",
}


def sniff_image_type(payload: bytes) -> Optional[str]:
    """Identify the image type from its leading bytes."""
    for signature, mime in MAGIC_NUMBERS.items():
        if payload.startswith(signature):
            return mime
    # WebP: "RIFF" .... "WEBP"
    if payload[:4] == b"RIFF" and payload[8:12] == b"WEBP":
        return "image/webp"
    return None


async def read_and_validate(upload: UploadFile) -> Tuple[bytes, str]:
    """Read an upload, enforcing size and real image type.

    Returns ``(payload, detected_mime)``.
    """
    payload = await upload.read()
    await upload.close()

    if not payload:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded file is empty.",
        )

    if len(payload) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=(
                f"Image is {len(payload) / 1_048_576:.1f} MB; the limit is "
                f"{settings.max_upload_mb} MB. Please resize and try again."
            ),
        )

    detected = sniff_image_type(payload)
    if detected is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=(
                "That file is not a supported image. Upload a JPEG, PNG, WebP or BMP "
                "photograph of a leaf."
            ),
        )

    if detected not in settings.allowed_image_types:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Image type {detected} is not allowed.",
        )

    return payload, detected


def store_image(payload: bytes, prediction_id: str, mime: str = "image/jpeg") -> Optional[str]:
    """Persist an upload under ``uploads/YYYY/MM/`` and return the relative path.

    Returns ``None`` when storage is disabled or the write fails - never let a
    disk problem lose the user's diagnosis.
    """
    if not settings.store_uploads:
        return None

    extension = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/bmp": ".bmp"}.get(
        mime, ".jpg"
    )
    now = datetime.now(timezone.utc)
    directory = Path(settings.upload_dir) / f"{now.year:04d}" / f"{now.month:02d}"

    try:
        directory.mkdir(parents=True, exist_ok=True)
        filename = f"{prediction_id}{extension}"
        (directory / filename).write_bytes(payload)
        return str(Path(f"{now.year:04d}") / f"{now.month:02d}" / filename)
    except OSError as exc:
        logger.warning("Could not store upload %s: %s", prediction_id, exc)
        return None


def resolve_stored_image(relative_path: str) -> Optional[Path]:
    """Map a stored relative path back to a file, refusing traversal attempts."""
    root = Path(settings.upload_dir).resolve()
    try:
        candidate = (root / relative_path).resolve()
    except (OSError, ValueError):
        return None
    # `is_relative_to` blocks ../../etc/passwd style paths.
    if not candidate.is_relative_to(root) or not candidate.is_file():
        return None
    return candidate


def delete_stored_image(relative_path: Optional[str]) -> bool:
    """Remove a stored upload. Returns False when there was nothing to delete."""
    path = resolve_stored_image(relative_path) if relative_path else None
    if path is None:
        return False
    try:
        path.unlink()
        return True
    except OSError as exc:
        logger.warning("Could not delete stored image %s: %s", relative_path, exc)
        return False


def image_checksum(payload: bytes) -> str:
    """Stable id for a picture - lets repeated uploads be recognised."""
    return hashlib.sha256(payload).hexdigest()[:32]
