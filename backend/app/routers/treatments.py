"""Browse the treatment knowledge base without running a prediction."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, status

from ..schemas.common import TreatmentDetail, TreatmentSummary
from ..services.knowledge import get_knowledge_base

router = APIRouter(prefix="/treatments", tags=["treatments"])


@router.get("", response_model=List[TreatmentSummary], summary="List every disease in the knowledge base")
async def list_treatments(
    crop: Optional[str] = Query(default=None, description="Filter by crop, e.g. 'Tomato'."),
    pathogen_type: Optional[str] = Query(
        default=None, pattern="^(fungal|bacterial|viral|pest|none)$"
    ),
) -> List[TreatmentSummary]:
    knowledge = get_knowledge_base()
    entries = [
        {"class_name": name, **entry} for name, entry in sorted(knowledge.diseases.items())
    ]
    if crop:
        entries = [e for e in entries if e["crop"].lower() == crop.strip().lower()]
    if pathogen_type:
        entries = [e for e in entries if e["pathogen_type"] == pathogen_type]

    return [
        TreatmentSummary(
            class_name=e["class_name"],
            crop=e["crop"],
            disease=e["disease"],
            pathogen_type=e["pathogen_type"],
            summary=e["summary"],
        )
        for e in entries
    ]


@router.get("/crops", summary="Crops covered by the knowledge base")
async def list_crops() -> Dict[str, Any]:
    knowledge = get_knowledge_base()
    crops = knowledge.crops()
    return {
        "count": len(crops),
        "crops": [
            {"crop": crop, "diseases": len(knowledge.for_crop(crop))} for crop in crops
        ],
    }


@router.get("/search", response_model=List[TreatmentSummary], summary="Search diseases and symptoms")
async def search_treatments(
    q: str = Query(..., min_length=2, max_length=100),
    limit: int = Query(default=20, ge=1, le=50),
) -> List[TreatmentSummary]:
    return [TreatmentSummary(**hit) for hit in get_knowledge_base().search(q, limit=limit)]


@router.get("/{class_name}", response_model=TreatmentDetail, summary="Full entry for one disease")
async def get_treatment(class_name: str) -> TreatmentDetail:
    entry = get_knowledge_base().get(class_name)
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No knowledge-base entry for '{class_name}'.",
        )
    return TreatmentDetail(class_name=class_name, **entry)


@router.get(
    "/{class_name}/recommendation",
    summary="Severity-aware treatment plan for one disease",
)
async def get_recommendation(
    class_name: str,
    severity_level: str = Query(default="Moderate", pattern="^(Healthy|Mild|Moderate|Severe)$"),
    prefer_organic: bool = Query(default=False),
    confidence: Optional[float] = Query(
        default=None, ge=0, le=1, description="Diagnosis confidence; a low value adds a caution note."
    ),
) -> Dict[str, Any]:
    """The same plan the detection endpoint returns, without uploading an image."""
    knowledge = get_knowledge_base()
    if not knowledge.has(class_name):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No knowledge-base entry for '{class_name}'.",
        )
    return knowledge.recommend(
        class_name, severity_level=severity_level, prefer_organic=prefer_organic, confidence=confidence
    )
