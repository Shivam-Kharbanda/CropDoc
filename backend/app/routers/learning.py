"""Active learning: the model asks farmers about the scans it is least sure of.

* ``/learning/review-queue`` - the signed-in farmer's uncertain scans that still
  have no confirmation, most uncertain first.
* ``/learning/summary`` - how much farmer-labelled data has been collected and
  which diseases the model confuses in the field (aggregate numbers only).
* ``/learning/export.zip`` - for maintainers (``ADMIN_EMAILS``): the labelled
  photos in one folder per class, ready for fine-tuning with ``cropdoc.train``.
"""

from __future__ import annotations

import csv
import io
import tempfile
import zipfile
from collections import Counter
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse

from ..core.config import settings
from ..core.security import get_current_user_id
from ..db.mongo import Database, get_database
from ..db.repositories import DASHBOARD_SCAN_LIMIT, FeedbackRepository, PredictionRepository, UserRepository
from ..schemas.prediction import HistoryItem
from ..services.inference import ModelManager, get_model_manager
from ..services.knowledge import get_knowledge_base
from ..services.storage import resolve_stored_image

router = APIRouter(prefix="/learning", tags=["learning"])


def _label_from_feedback(prediction: Dict[str, Any], feedback: Dict[str, Any]) -> str | None:
    """The farmer-confirmed class: the prediction if confirmed, else the correction (if named)."""
    if feedback.get("was_correct"):
        return prediction.get("class_name")
    return feedback.get("actual_class") or None


async def _labelled_pairs(database: Database) -> List[tuple]:
    entries = await FeedbackRepository(database).collection.find_many({}, limit=DASHBOARD_SCAN_LIMIT)
    ids = list({entry["prediction_id"] for entry in entries if entry.get("prediction_id")})
    predictions: Dict[str, Dict[str, Any]] = {}
    for start in range(0, len(ids), 500):
        chunk = ids[start : start + 500]
        for record in await PredictionRepository(database).collection.find_many({"id": {"$in": chunk}}):
            predictions[record["id"]] = record
    pairs = []
    for entry in entries:
        prediction = predictions.get(entry.get("prediction_id"))
        if prediction is None:
            continue  # guest scans are never stored, so their feedback has no photo
        label = _label_from_feedback(prediction, entry)
        if label:
            pairs.append((prediction, entry, label))
    return pairs


@router.get("/review-queue", summary="Your uncertain scans that still need a yes/no from you")
async def review_queue(
    limit: int = Query(default=10, ge=1, le=50),
    user_id: str = Depends(get_current_user_id),
    database: Database = Depends(get_database),
) -> Dict[str, Any]:
    candidates = await PredictionRepository(database).review_candidates(user_id)
    feedback = FeedbackRepository(database)
    pending = []
    for record in candidates:
        if await feedback.for_user_prediction(record["id"], user_id) is None:
            pending.append(record)
    pending.sort(key=lambda r: -(r.get("uncertainty") or 0.0))
    return {
        "total": len(pending),
        "items": [HistoryItem(**record).model_dump() for record in pending[:limit]],
    }


@router.get("/summary", summary="Farmer-labelled data collected so far")
async def learning_summary(
    database: Database = Depends(get_database),
    models: ModelManager = Depends(get_model_manager),
) -> Dict[str, Any]:
    pairs = await _labelled_pairs(database)
    knowledge = get_knowledge_base()
    confusions: Counter = Counter()
    for prediction, entry, label in pairs:
        if label != prediction.get("class_name"):
            confusions[(prediction.get("class_name"), label)] += 1
    needs_review = await PredictionRepository(database).collection.count({"needs_review": True})
    info = models.info()
    return {
        "labelled_examples": len(pairs),
        "confirmed": sum(1 for _, entry, _ in pairs if entry.get("was_correct")),
        "corrected": sum(1 for _, entry, _ in pairs if not entry.get("was_correct")),
        "scans_flagged_for_review": needs_review,
        "classes_covered": len({label for _, _, label in pairs}),
        "top_confusions": [
            {
                "predicted": knowledge.display_names(predicted)["label"] if predicted else "Unknown",
                "actual": knowledge.display_names(actual)["label"],
                "count": count,
            }
            for (predicted, actual), count in confusions.most_common(5)
        ],
        "calibration": info.get("calibration") if info.get("loaded") else None,
    }


@router.get("/export.zip", summary="Download farmer-labelled photos for retraining (maintainers only)")
async def export_dataset(
    user_id: str = Depends(get_current_user_id),
    database: Database = Depends(get_database),
) -> StreamingResponse:
    user = await UserRepository(database).get_by_id(user_id)
    admins = {email.strip().lower() for email in settings.admin_emails}
    if not user or user.get("email", "").lower() not in admins:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only maintainers listed in ADMIN_EMAILS can export training data.",
        )

    pairs = await _labelled_pairs(database)
    spool = tempfile.SpooledTemporaryFile(max_size=64 * 1024 * 1024)
    manifest = io.StringIO()
    writer = csv.writer(manifest)
    writer.writerow(["file", "label", "model_prediction", "farmer_confirmed", "uncertainty", "created_at"])
    written = 0
    with zipfile.ZipFile(spool, "w", compression=zipfile.ZIP_STORED) as archive:
        for prediction, entry, label in pairs:
            path = resolve_stored_image(prediction["image_path"]) if prediction.get("image_path") else None
            if path is None:
                continue
            name = f"{label}/{prediction['id']}{path.suffix.lower()}"
            archive.write(path, name)
            writer.writerow(
                [
                    name,
                    label,
                    prediction.get("class_name"),
                    bool(entry.get("was_correct")),
                    prediction.get("uncertainty"),
                    prediction.get("created_at"),
                ]
            )
            written += 1
        archive.writestr("manifest.csv", manifest.getvalue())
        archive.writestr(
            "README.txt",
            f"{written} farmer-labelled leaf photos, one folder per class.\n"
            "To use them, copy each class folder into your training data "
            "(e.g. ml/data/PlantVillage_full/train/<class>/) and retrain; manifest.csv lists where "
            "the model was wrong.\n",
        )
    spool.seek(0)

    def stream():
        try:
            while chunk := spool.read(1024 * 1024):
                yield chunk
        finally:
            spool.close()

    return StreamingResponse(
        stream(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="cropdoc-farmer-labels.zip"'},
    )
