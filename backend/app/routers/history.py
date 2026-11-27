"""Scan history, stored images, feedback and report downloads."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import FileResponse

from ..core.security import get_current_user_id, get_optional_user_id
from ..db.mongo import Database, get_database
from ..db.repositories import FeedbackRepository, PredictionRepository, UserRepository
from ..schemas.common import MessageResponse
from ..schemas.prediction import (
    FeedbackRequest,
    FeedbackResponse,
    HistoryItem,
    HistoryPage,
    ScanDetail,
)
from ..services.knowledge import get_knowledge_base
from ..services.reports import build_history_csv, build_prediction_pdf, needs_review
from ..services.storage import delete_stored_image, resolve_stored_image

router = APIRouter(prefix="/history", tags=["history"])


@router.get("", response_model=HistoryPage, summary="Paginated scan history")
async def list_history(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    crop: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None, pattern="^(Healthy|Mild|Moderate|Severe)$"),
    healthy_only: Optional[bool] = Query(default=None),
    search: Optional[str] = Query(default=None, max_length=100),
    user_id: str = Depends(get_current_user_id),
    database: Database = Depends(get_database),
) -> HistoryPage:
    repository = PredictionRepository(database)
    records = await repository.list_for_user(
        user_id, skip=skip, limit=limit, crop=crop, severity=severity,
        healthy_only=healthy_only, search=search,
    )
    total = await repository.count_for_user(
        user_id, crop=crop, severity=severity, healthy_only=healthy_only, search=search
    )
    return HistoryPage(
        items=[HistoryItem(**record) for record in records],
        total=total,
        skip=skip,
        limit=limit,
        has_more=skip + len(records) < total,
    )


@router.get("/export.csv", summary="Download the full history as CSV")
async def export_csv(
    user_id: str = Depends(get_current_user_id),
    database: Database = Depends(get_database),
) -> Response:
    records = await PredictionRepository(database).list_for_user(user_id, skip=0, limit=5000)
    return Response(
        content=build_history_csv(records),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="crop-scan-history.csv"'},
    )


@router.get("/{prediction_id}", response_model=ScanDetail, summary="One stored scan")
async def get_scan(
    prediction_id: str,
    user_id: str = Depends(get_current_user_id),
    database: Database = Depends(get_database),
) -> ScanDetail:
    record = await PredictionRepository(database).get(prediction_id, user_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scan not found.")
    feedback = await FeedbackRepository(database).for_user_prediction(prediction_id, user_id)
    return ScanDetail(**record, feedback=feedback)


@router.get("/{prediction_id}/image", summary="The stored leaf photograph")
async def get_scan_image(
    prediction_id: str,
    user_id: str = Depends(get_current_user_id),
    database: Database = Depends(get_database),
) -> FileResponse:
    record = await PredictionRepository(database).get(prediction_id, user_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scan not found.")

    relative = record.get("image_path")
    path = resolve_stored_image(relative) if relative else None
    if path is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No stored image for this scan.",
        )
    return FileResponse(path)


@router.get("/{prediction_id}/report.pdf", summary="Printable diagnosis report")
async def get_scan_report(
    prediction_id: str,
    prefer_organic: bool = Query(default=False),
    user_id: str = Depends(get_current_user_id),
    database: Database = Depends(get_database),
) -> Response:
    """Regenerates the treatment plan from the stored diagnosis and renders a PDF."""
    record = await PredictionRepository(database).get(prediction_id, user_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scan not found.")

    # Same rule as the website: no shopping list for a result that needs review.
    recommendation = None if needs_review(record) else get_knowledge_base().recommend(
        class_name=record["class_name"],
        severity_level=record.get("severity_level") or "Moderate",
        prefer_organic=prefer_organic,
        confidence=record.get("confidence"),
    )
    user = await UserRepository(database).get_by_id(user_id)

    try:
        pdf = build_prediction_pdf(record, recommendation, risk=None, user=user)
    except ImportError as exc:  # reportlab missing
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="PDF generation requires reportlab: pip install reportlab",
        ) from exc

    filename = f"diagnosis-{prediction_id[:8]}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/{prediction_id}", response_model=MessageResponse, summary="Delete a scan")
async def delete_scan(
    prediction_id: str,
    user_id: str = Depends(get_current_user_id),
    database: Database = Depends(get_database),
) -> MessageResponse:
    repository = PredictionRepository(database)
    record = await repository.get(prediction_id, user_id)
    if record is None or not await repository.delete(prediction_id, user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scan not found.")
    # The photo (and any comment about it) is personal data - it must not outlive
    # the scan the farmer deleted.
    delete_stored_image(record.get("image_path"))
    await FeedbackRepository(database).delete_for_user_prediction(prediction_id, user_id)
    return MessageResponse(message="Scan deleted.")


# --------------------------------------------------------------------------------------
# Feedback - farmers confirming or correcting the diagnosis
# --------------------------------------------------------------------------------------
feedback_router = APIRouter(prefix="/feedback", tags=["feedback"])


@feedback_router.post("", response_model=FeedbackResponse, summary="Report whether a diagnosis was right")
async def submit_feedback(
    payload: FeedbackRequest,
    user_id: Optional[str] = Depends(get_optional_user_id),
    database: Database = Depends(get_database),
) -> FeedbackResponse:
    """Captures ground truth from the field - the basis for future retraining."""
    if payload.actual_class and not get_knowledge_base().has(payload.actual_class):
        raise HTTPException(
            status_code=422,
            detail=f"Unknown class '{payload.actual_class}'. See GET /api/treatments for valid values.",
        )

    document = await FeedbackRepository(database).save(
        prediction_id=payload.prediction_id,
        user_id=user_id,
        was_correct=payload.was_correct,
        actual_class=payload.actual_class,
        comment=payload.comment,
    )
    return FeedbackResponse(
        id=document["id"],
        prediction_id=payload.prediction_id,
        was_correct=payload.was_correct,
        message="Thank you - your feedback helps improve the model.",
    )


@feedback_router.get("/summary", summary="Field-reported accuracy")
async def feedback_summary(database: Database = Depends(get_database)) -> dict:
    return await FeedbackRepository(database).accuracy_summary()
