"""Report generation - a printable PDF diagnosis sheet and CSV history export.

The PDF is the artefact a farmer can carry to an agri-input dealer: it names the
disease, the severity, the exact products and doses, and the safety notes.
"""

from __future__ import annotations

import base64
import csv
import io
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .knowledge import get_knowledge_base

logger = logging.getLogger("cropdoc.reports")

SEVERITY_COLOURS = {
    "Healthy": (0.13, 0.55, 0.24),
    "Mild": (0.85, 0.65, 0.13),
    "Moderate": (0.90, 0.49, 0.13),
    "Severe": (0.78, 0.16, 0.16),
}

#: Same bar as the model's leaf check and the website (frontend/src/utils/prediction.js).
MIN_LEAF_LIKENESS = 0.12


def needs_review(record: Dict[str, Any]) -> bool:
    """True when the website withholds treatment guidance for this scan, so the PDF must too."""
    likeness = record.get("leaf_likeness")
    return bool(
        record.get("low_confidence")
        or (isinstance(likeness, (int, float)) and likeness < MIN_LEAF_LIKENESS)
        or record.get("trust_verdict") == "unknown"
    )


def _certainty_notes(record: Dict[str, Any]) -> List[str]:
    """Plain-language warnings about how far the diagnosis can be trusted."""
    notes: List[str] = []
    likeness = record.get("leaf_likeness")
    verdict = record.get("trust_verdict")
    if isinstance(likeness, (int, float)) and likeness < MIN_LEAF_LIKENESS:
        notes.append("this photo did not pass the leaf-image check, so the predicted class may not be meaningful.")
    elif verdict == "unknown":
        notes.append(
            "the model did not recognise this photo as any disease it knows - it may be a crop or "
            "disease outside its training."
        )
    if record.get("low_confidence"):
        notes.append(
            "the model's confidence was low for this image. Confirm the diagnosis with a clearer "
            "photograph before purchasing chemicals."
        )
    if verdict == "ambiguous":
        knowledge = get_knowledge_base()
        names = [knowledge.display_names(name)["label"] for name in record.get("prediction_set") or []]
        if len(names) > 1:
            notes.append(f"the model could not separate {', '.join(names)}. Compare their symptoms before spraying.")
    elif verdict == "uncertain":
        notes.append("the model was less sure about this photo than usual. Check the symptoms before spraying.")
    return notes


def _decode_data_uri(data_uri: Optional[str]) -> Optional[bytes]:
    """Turn a ``data:image/png;base64,...`` string back into bytes."""
    if not data_uri or "," not in data_uri:
        return None
    try:
        return base64.b64decode(data_uri.split(",", 1)[1])
    except (ValueError, TypeError):
        return None


def build_prediction_pdf(
    record: Dict[str, Any],
    recommendation: Optional[Dict[str, Any]] = None,
    risk: Optional[Dict[str, Any]] = None,
    user: Optional[Dict[str, Any]] = None,
) -> bytes:
    """Render a one-to-two page diagnosis report."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader
    from reportlab.platypus import (
        Image as RLImage,
        KeepTogether,
        ListFlowable,
        ListItem,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"Crop Disease Report - {record.get('label', 'Diagnosis')}",
        author="Smart Crop Disease Detection & Treatment Recommendation",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle", parent=styles["Title"], fontSize=17, spaceAfter=2, textColor=colors.HexColor("#14532d")
    )
    subtitle_style = ParagraphStyle(
        "ReportSubtitle", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#4b5563"), spaceAfter=10
    )
    heading_style = ParagraphStyle(
        "SectionHeading", parent=styles["Heading2"], fontSize=12, spaceBefore=10, spaceAfter=4,
        textColor=colors.HexColor("#166534"),
    )
    body_style = ParagraphStyle("Body", parent=styles["Normal"], fontSize=9.5, leading=13, alignment=TA_LEFT)
    small_style = ParagraphStyle(
        "Small", parent=styles["Normal"], fontSize=7.5, leading=10, textColor=colors.HexColor("#6b7280")
    )

    story: List[Any] = []

    # -- header ------------------------------------------------------------------------
    story.append(Paragraph("Crop Disease Diagnosis Report", title_style))
    generated = datetime.now(timezone.utc).strftime("%d %B %Y, %H:%M UTC")
    who = f" &nbsp;|&nbsp; Farmer: {user['full_name']}" if user and user.get("full_name") else ""
    story.append(Paragraph(f"Generated {generated}{who}", subtitle_style))

    # -- diagnosis summary ---------------------------------------------------------------
    severity = record.get("severity_level") or "Unknown"
    severity_pct = record.get("severity_percentage")
    confidence = record.get("confidence")
    summary_rows = [
        ["Crop", record.get("crop", "-")],
        ["Diagnosis", record.get("label", "-")],
        ["Confidence", f"{confidence * 100:.1f} %" if isinstance(confidence, (int, float)) else "-"],
        [
            "Severity",
            f"{severity} ({severity_pct:.1f} % of leaf area affected)"
            if isinstance(severity_pct, (int, float))
            else severity,
        ],
        ["Pathogen type", (record.get("pathogen_type") or "-").title()],
        ["Scan reference", record.get("id", "-")],
    ]
    table = Table(summary_rows, colWidths=[38 * mm, 130 * mm])
    table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#374151")),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f0fdf4")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d1d5db")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(table)

    for note in _certainty_notes(record):
        story.append(Spacer(1, 4))
        story.append(Paragraph(f"<b>Note:</b> {note}", body_style))

    # -- images ---------------------------------------------------------------------------
    thumbnails = []
    for key, caption in (("gradcam_image", "Model attention (Grad-CAM)"),
                         ("severity_overlay_image", "Detected lesions")):
        raw = _decode_data_uri(record.get(key))
        if raw:
            try:
                thumbnails.append((RLImage(ImageReader(io.BytesIO(raw)), width=62 * mm, height=62 * mm), caption))
            except Exception:  # noqa: BLE001 - a broken thumbnail must not kill the report
                continue
    if thumbnails:
        story.append(Spacer(1, 8))
        image_row = Table(
            [[img for img, _ in thumbnails], [Paragraph(cap, small_style) for _, cap in thumbnails]],
            colWidths=[66 * mm] * len(thumbnails),
        )
        image_row.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("TOPPADDING", (0, 1), (-1, 1), 2)]))
        story.append(image_row)

    # -- recommendation --------------------------------------------------------------------
    if recommendation is None and needs_review(record):
        story.append(Paragraph("What to do now", heading_style))
        story.append(
            Paragraph(
                "Treatment guidance is withheld because this result needs review. Retake the photo or "
                "confirm the diagnosis with a local agricultural expert before treating the crop.",
                body_style,
            )
        )
    if recommendation:
        story.append(Paragraph("What to do now", heading_style))
        story.append(Paragraph(recommendation.get("strategy", ""), body_style))

        actions = recommendation.get("immediate_actions") or []
        if actions:
            story.append(Spacer(1, 4))
            story.append(
                ListFlowable(
                    [ListItem(Paragraph(a, body_style), leftIndent=10) for a in actions],
                    bulletType="bullet", start="•", leftIndent=12,
                )
            )

        chemicals = recommendation.get("chemical_treatments") or []
        if chemicals:
            story.append(Paragraph("Recommended chemical treatments", heading_style))
            rows = [["Product", "Dose", "Application", "PHI (days)"]]
            for item in chemicals:
                rows.append([
                    Paragraph(f"<b>{item.get('name', '-')}</b>", body_style),
                    Paragraph(str(item.get("dose", "-")), body_style),
                    Paragraph(str(item.get("method", "-")), body_style),
                    str(item.get("phi_days", "-")),
                ])
            story.append(_product_table(rows, Table, TableStyle, colors, mm))

        organics = recommendation.get("organic_treatments") or []
        if organics:
            story.append(Paragraph("Organic / biological alternatives", heading_style))
            rows = [["Product", "Dose", "Application", "Type"]]
            for item in organics:
                rows.append([
                    Paragraph(f"<b>{item.get('name', '-')}</b>", body_style),
                    Paragraph(str(item.get("dose", "-")), body_style),
                    Paragraph(str(item.get("method", "-")), body_style),
                    str(item.get("type", "-")),
                ])
            story.append(_product_table(rows, Table, TableStyle, colors, mm))

        fertilizers = recommendation.get("fertilizer_recommendations") or []
        if fertilizers:
            story.append(Paragraph("Nutrition support", heading_style))
            rows = [["Input", "Purpose", "Dose", "Timing"]]
            for item in fertilizers:
                rows.append([
                    Paragraph(f"<b>{item.get('name', '-')}</b>", body_style),
                    Paragraph(str(item.get("purpose", "-")), body_style),
                    Paragraph(str(item.get("dose", "-")), body_style),
                    Paragraph(str(item.get("timing", "-")), body_style),
                ])
            story.append(_product_table(rows, Table, TableStyle, colors, mm))

        schedule = recommendation.get("spray_schedule") or {}
        if schedule.get("required"):
            story.append(Paragraph("Spray schedule &amp; safety", heading_style))
            story.append(Paragraph(schedule.get("note", ""), body_style))
            safety = schedule.get("safety") or []
            if safety:
                story.append(Spacer(1, 3))
                story.append(
                    ListFlowable(
                        [ListItem(Paragraph(s, body_style), leftIndent=10) for s in safety],
                        bulletType="bullet", start="•", leftIndent=12,
                    )
                )

        prevention = recommendation.get("prevention") or []
        if prevention:
            story.append(Paragraph("Prevention for next season", heading_style))
            story.append(
                ListFlowable(
                    [ListItem(Paragraph(p, body_style), leftIndent=10) for p in prevention[:8]],
                    bulletType="bullet", start="•", leftIndent=12,
                )
            )

    # -- weather risk -----------------------------------------------------------------------
    if risk and risk.get("applicable"):
        story.append(Paragraph("Weather-based spread risk", heading_style))
        story.append(
            Paragraph(
                f"<b>Current risk: {risk.get('risk_level')} ({risk.get('risk_score')}/100)</b><br/>"
                f"{risk.get('response_explanation', '')}",
                body_style,
            )
        )
        outlook = risk.get("outlook") or []
        if outlook:
            rows = [["Date", "Risk", "Score", "Avg temp", "Max RH", "Rain"]]
            for day in outlook[:5]:
                rows.append([
                    str(day.get("date", "-")),
                    str(day.get("risk_level", "-")),
                    f"{day.get('risk_score', 0):.0f}",
                    f"{day.get('temp_avg_c', '-')} C",
                    f"{day.get('humidity_max_pct', '-')} %",
                    f"{day.get('rain_total_mm', 0)} mm",
                ])
            outlook_table = Table(rows, colWidths=[28 * mm, 26 * mm, 18 * mm, 26 * mm, 24 * mm, 24 * mm])
            outlook_table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dcfce7")),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d1d5db")),
                        ("ALIGN", (2, 1), (-1, -1), "CENTER"),
                    ]
                )
            )
            story.append(Spacer(1, 4))
            story.append(outlook_table)

        advice = risk.get("advice") or []
        if advice:
            story.append(Spacer(1, 4))
            story.append(
                ListFlowable(
                    [ListItem(Paragraph(a, body_style), leftIndent=10) for a in advice],
                    bulletType="bullet", start="•", leftIndent=12,
                )
            )

    # -- footer -----------------------------------------------------------------------------
    story.append(Spacer(1, 12))
    disclaimer = (recommendation or {}).get("disclaimer") or (
        "Pesticide registration and permitted doses vary by country and state. Confirm with your "
        "local agricultural extension officer and read the product label before spraying."
    )
    story.append(Paragraph(f"<b>Disclaimer:</b> {disclaimer}", small_style))
    story.append(Spacer(1, 4))
    story.append(
        Paragraph(
            "Generated by the Smart Crop Disease Detection &amp; Treatment Recommendation system "
            "(UIET, Panjab University). This report is decision support, not a substitute for "
            "professional agronomic advice.",
            small_style,
        )
    )

    document.build(story)
    return buffer.getvalue()


def _product_table(rows, Table, TableStyle, colors, mm):
    """Shared styling for the product tables."""
    table = Table(rows, colWidths=[44 * mm, 28 * mm, 72 * mm, 22 * mm], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dcfce7")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 9),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d1d5db")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return table


def build_history_csv(records: List[Dict[str, Any]]) -> str:
    """Flat CSV export of a user's scan history."""
    columns = [
        "id", "created_at", "crop", "label", "class_name", "confidence",
        "is_healthy", "pathogen_type", "severity_level", "severity_percentage",
        "lesion_count", "low_confidence", "spread_risk_level", "spread_risk_score",
        "location", "notes",
    ]
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for record in records:
        row = {key: _csv_safe(value) for key, value in record.items()}
        created = row.get("created_at")
        if isinstance(created, datetime):
            row["created_at"] = created.isoformat()
        writer.writerow(row)
    return buffer.getvalue()


def _csv_safe(value: Any) -> Any:
    """Neutralise spreadsheet formula injection in free-text cells (notes, location)."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value
