"""Treatment knowledge base and the recommendation engine.

Turns a *(disease, severity)* pair into a concrete, ordered action plan:
what to do today, which chemical or organic product to use at what dose, what
to feed the crop, and how to stop it coming back.

The severity level genuinely changes the advice - that is the point of pairing
the classifier with the OpenCV severity estimate:

===========  ===================================================================
Healthy      Maintenance only. No pesticide is recommended for a healthy leaf.
Mild         Biological / organic first, plus a protectant. Cheapest effective
             intervention, and it keeps residues off the crop.
Moderate     Systemic curative + protectant on a defined schedule.
Severe       Full alternating programme plus salvage and containment steps.
===========  ===================================================================
"""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..core.config import settings

logger = logging.getLogger("cropdoc.knowledge")

SEVERITY_ORDER = ["Healthy", "Mild", "Moderate", "Severe"]

#: How urgently the farmer should act, per severity band.
URGENCY = {
    "Healthy": {"level": "none", "act_within_days": None, "colour": "green"},
    "Mild": {"level": "low", "act_within_days": 7, "colour": "yellow"},
    "Moderate": {"level": "high", "act_within_days": 3, "colour": "orange"},
    "Severe": {"level": "critical", "act_within_days": 1, "colour": "red"},
}

#: Diseases that no chemical can cure - the advice must say so plainly rather
#: than sell the farmer a spray that cannot work.
INCURABLE_PATHOGENS = {"viral"}


class TreatmentKnowledgeBase:
    """Loads ``treatments.json`` and answers recommendation queries."""

    def __init__(self, path: Optional[str] = None) -> None:
        self.path = Path(path or settings.treatments_path)
        if not self.path.exists():
            raise FileNotFoundError(f"Treatment knowledge base not found: {self.path}")
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        self.version: str = payload.get("version", "unknown")
        self.disclaimer: str = payload.get("disclaimer", "")
        self.units: Dict[str, str] = payload.get("units", {})
        self.diseases: Dict[str, Dict[str, Any]] = payload["diseases"]
        logger.info("Loaded treatment knowledge base v%s (%d classes)", self.version, len(self.diseases))

    # -- lookups -------------------------------------------------------------------------
    def has(self, class_name: str) -> bool:
        return class_name in self.diseases

    def get(self, class_name: str) -> Optional[Dict[str, Any]]:
        return self.diseases.get(class_name)

    def all_classes(self) -> List[str]:
        return sorted(self.diseases)

    def crops(self) -> List[str]:
        return sorted({entry["crop"] for entry in self.diseases.values()})

    def for_crop(self, crop: str) -> List[Dict[str, Any]]:
        wanted = crop.strip().lower()
        return [
            {"class_name": name, **entry}
            for name, entry in sorted(self.diseases.items())
            if entry["crop"].lower() == wanted
        ]

    def display_names(self, class_name: str) -> Dict[str, str]:
        """Crop/disease/label for the UI, preferring the curated knowledge-base spelling.

        The raw dataset folder names carry typos ("Haunglongbing") and odd forms
        ("Pepper, Bell"); using one source keeps every screen consistent.
        """
        entry = self.get(class_name)
        if entry is not None:
            crop, disease = entry["crop"], entry["disease"]
        else:
            from cropdoc.labels import pretty_crop, pretty_disease

            crop, disease = pretty_crop(class_name), pretty_disease(class_name)
        return {"crop": crop, "disease": disease, "label": f"{crop} - {disease}"}

    def pathogen_type(self, class_name: str) -> str:
        entry = self.get(class_name)
        if entry is not None:
            return entry.get("pathogen_type", "unknown")
        from cropdoc.labels import pathogen_type

        return pathogen_type(class_name)

    def search(self, term: str, limit: int = 20) -> List[Dict[str, Any]]:
        """Free-text search across crop, disease, pathogen and symptoms."""
        needle = term.strip().lower()
        if not needle:
            return []
        hits: List[Dict[str, Any]] = []
        for name, entry in self.diseases.items():
            haystack = " ".join(
                [
                    name,
                    entry.get("crop", ""),
                    entry.get("disease", ""),
                    entry.get("scientific_name") or "",
                    entry.get("summary", ""),
                    " ".join(entry.get("symptoms", [])),
                ]
            ).lower()
            if needle in haystack:
                hits.append(
                    {
                        "class_name": name,
                        "crop": entry["crop"],
                        "disease": entry["disease"],
                        "pathogen_type": entry["pathogen_type"],
                        "summary": entry["summary"],
                    }
                )
            if len(hits) >= limit:
                break
        return hits

    # -- the recommendation engine ------------------------------------------------------
    def recommend(
        self,
        class_name: str,
        severity_level: str = "Moderate",
        prefer_organic: bool = False,
        confidence: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Build the action plan shown on the results screen."""
        entry = self.get(class_name)
        if entry is None:
            return self._unknown_disease_response(class_name, severity_level)

        severity_level = severity_level if severity_level in SEVERITY_ORDER else "Moderate"
        pathogen_type = entry.get("pathogen_type", "unknown")
        is_healthy = pathogen_type == "none"
        incurable = pathogen_type in INCURABLE_PATHOGENS

        chemical = list(entry.get("chemical") or [])
        organic = list(entry.get("biological_organic") or [])
        fertilizer = list(entry.get("fertilizer") or [])

        # --- what to actually apply, given the severity -------------------------------
        if is_healthy or severity_level == "Healthy":
            recommended_chemical: List[Dict[str, Any]] = []
            recommended_organic = organic[:2]
            strategy = (
                "No treatment required. Keep up preventive practices and monitoring."
            )
        elif severity_level == "Mild":
            recommended_organic = organic[:3]
            # At mild severity a protectant is enough - a protectant is one with
            # no curative claim, which in this KB is signalled by the caution text.
            protectants = [c for c in chemical if _is_protectant(c)]
            recommended_chemical = (protectants or chemical)[:2]
            strategy = (
                "Early infection. Start with biological/organic control plus a protectant "
                "spray; that is usually enough at this stage and avoids unnecessary residues."
            )
        elif severity_level == "Moderate":
            recommended_organic = organic[:2]
            systemics = [c for c in chemical if not _is_protectant(c)]
            recommended_chemical = (systemics[:2] + [c for c in chemical if _is_protectant(c)][:1])[:3]
            strategy = (
                "Established infection. Use a systemic curative together with a protectant, "
                "and keep to the spray interval - skipping a round is what lets it rebound."
            )
        else:  # Severe
            recommended_organic = organic[:2]
            recommended_chemical = chemical[:4]
            strategy = (
                "Advanced infection. Run a full alternating programme (rotate modes of action), "
                "remove the worst-affected material, and act on the containment steps below."
            )

        if prefer_organic and not is_healthy:
            recommended_organic = organic
            recommended_chemical = recommended_chemical[:1]
            strategy += (
                " Organic preference applied: chemical options are shown only as a fallback "
                "if the biological programme does not hold the disease."
            )

        if incurable and not is_healthy:
            recommended_chemical = chemical
            strategy = (
                "This is a viral disease - no spray can cure an infected plant. "
                "The products listed target the INSECT VECTOR that spreads it. "
                "Remove infected plants and protect the healthy ones."
            )

        severity_actions = entry.get("severity_actions", {})
        immediate = severity_actions.get(severity_level) or severity_actions.get("Healthy") or []

        plan = {
            "class_name": class_name,
            "crop": entry["crop"],
            "disease": entry["disease"],
            "scientific_name": entry.get("scientific_name"),
            "pathogen_type": pathogen_type,
            "is_healthy": is_healthy,
            "curable": not incurable,
            "summary": entry.get("summary", ""),
            "symptoms": entry.get("symptoms", []),
            "severity_level": severity_level,
            "urgency": URGENCY[severity_level],
            "strategy": strategy,
            "immediate_actions": immediate,
            "chemical_treatments": recommended_chemical,
            "organic_treatments": recommended_organic,
            "fertilizer_recommendations": fertilizer,
            "prevention": entry.get("prevention", []),
            "spread_rate": entry.get("spread_rate", "unknown"),
            "potential_yield_loss": entry.get("yield_loss_pct", "unknown"),
            "spray_schedule": self._spray_schedule(recommended_chemical, severity_level),
            "all_chemical_options": chemical,
            "all_organic_options": organic,
            "disclaimer": self.disclaimer,
            "knowledge_base_version": self.version,
        }

        if confidence is not None and confidence < settings.confidence_threshold:
            plan["caution"] = (
                f"The diagnosis confidence is only {confidence * 100:.0f} %. "
                "Confirm the disease with a second clear photograph, or with your local "
                "extension officer, before spending money on chemicals."
            )
        return plan

    # -- helpers -------------------------------------------------------------------------
    @staticmethod
    def _spray_schedule(treatments: List[Dict[str, Any]], severity_level: str) -> Dict[str, Any]:
        """A concrete calendar rather than a vague 'spray regularly'."""
        if not treatments:
            return {"required": False, "note": "No spraying required."}

        intervals = [
            int(t["interval_days"])
            for t in treatments
            if isinstance(t.get("interval_days"), (int, float)) and t["interval_days"] > 0
        ]
        interval = min(intervals) if intervals else 10
        rounds = {"Mild": 2, "Moderate": 3, "Severe": 4}.get(severity_level, 3)

        return {
            "required": True,
            "interval_days": interval,
            "planned_rounds": rounds,
            "rotate_products": len(treatments) > 1,
            "note": (
                f"Apply every {interval} days for about {rounds} rounds, then reassess. "
                + (
                    "Alternate between the listed products so the pathogen does not build "
                    "resistance to a single mode of action."
                    if len(treatments) > 1
                    else "Re-scout before each round."
                )
            ),
            "safety": [
                "Wear gloves, mask and full-sleeved clothing while mixing and spraying.",
                "Spray in the early morning or late evening, never in strong midday sun or wind.",
                "Observe the pre-harvest interval (PHI) printed for each product before picking.",
                "Never mix products not stated as compatible on the label.",
                "Keep children, livestock and beehives away from treated areas until dry.",
            ],
        }

    @staticmethod
    def _unknown_disease_response(class_name: str, severity_level: str) -> Dict[str, Any]:
        """Graceful answer when the model knows a class the KB does not."""
        return {
            "class_name": class_name,
            "crop": "Unknown",
            "disease": class_name,
            "pathogen_type": "unknown",
            "is_healthy": False,
            "curable": True,
            "summary": "No treatment entry is available for this class in the knowledge base.",
            "symptoms": [],
            "severity_level": severity_level,
            "urgency": URGENCY.get(severity_level, URGENCY["Moderate"]),
            "strategy": "Consult your local agricultural extension officer for a diagnosis.",
            "immediate_actions": [
                "Photograph the affected leaves from several angles.",
                "Isolate or remove badly affected plants to slow any spread.",
                "Contact your nearest Krishi Vigyan Kendra or extension officer.",
            ],
            "chemical_treatments": [],
            "organic_treatments": [],
            "fertilizer_recommendations": [],
            "prevention": [],
            "spread_rate": "unknown",
            "potential_yield_loss": "unknown",
            "spray_schedule": {"required": False, "note": "Get a confirmed diagnosis first."},
            "all_chemical_options": [],
            "all_organic_options": [],
            "disclaimer": "",
            "knowledge_base_version": "unknown",
        }


def _is_protectant(treatment: Dict[str, Any]) -> bool:
    """True when a product only prevents infection (no curative action)."""
    caution = (treatment.get("caution") or "").lower()
    return "protectant only" in caution


@lru_cache
def get_knowledge_base() -> TreatmentKnowledgeBase:
    """Cached singleton - the JSON is parsed once per process."""
    return TreatmentKnowledgeBase()
