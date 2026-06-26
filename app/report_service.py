from __future__ import annotations

import io
import uuid
from pathlib import Path

from minio import Minio
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Analysis, Clinic, User
from app.models_documents import GeneratedDocument
from app.storage import storage


settings = get_settings()


def generate_doctor_report(
    db: Session,
    *,
    analysis: Analysis,
    doctor: User,
    patient: User,
) -> tuple[GeneratedDocument, bytes]:
    clinic = db.get(Clinic, analysis.clinic_id)
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        title=f"EndoScan analysis {analysis.id}",
        author=doctor.full_name,
    )
    styles = getSampleStyleSheet()
    story = [
        Paragraph("EndoScan AI - Doctor Final Report", styles["Title"]),
        Spacer(1, 12),
        Paragraph(f"Clinic: {clinic.name if clinic else '-'}", styles["BodyText"]),
        Paragraph(f"Doctor: {doctor.full_name}", styles["BodyText"]),
        Paragraph(f"Patient: {patient.full_name}", styles["BodyText"]),
        Paragraph(f"Analysis ID: {analysis.id}", styles["BodyText"]),
        Spacer(1, 12),
        Paragraph("Doctor final conclusion", styles["Heading2"]),
        Paragraph(
            analysis.doctor_final_note or "Final note is not available.",
            styles["BodyText"],
        ),
        Spacer(1, 12),
        Paragraph("AI-assisted context", styles["Heading2"]),
        Paragraph(
            (
                f"AI label: {analysis.ai_label or '-'}; "
                f"confidence: {analysis.ai_confidence if analysis.ai_confidence is not None else '-'}; "
                f"risk: {analysis.risk_level.value if analysis.risk_level else '-'}."
            ),
            styles["BodyText"],
        ),
        Spacer(1, 12),
        Paragraph(
            "AI was used as decision support. The final clinical conclusion belongs to the doctor.",
            styles["Italic"],
        ),
    ]
    document.build(story)
    content = buffer.getvalue()
    key = f"clinics/{analysis.clinic_id}/reports/{uuid.uuid4()}.pdf"
    if storage.backend == "minio":
        assert isinstance(storage.client, Minio)
        storage.client.put_object(
            settings.minio_bucket,
            key,
            io.BytesIO(content),
            length=len(content),
            content_type="application/pdf",
        )
    else:
        path = settings.local_storage_dir / Path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    row = GeneratedDocument(
        clinic_id=analysis.clinic_id,
        generated_by=doctor.id,
        patient_id=patient.id,
        analysis_id=analysis.id,
        document_type="DOCTOR_FINAL_REPORT",
        storage_key=key,
        size_bytes=len(content),
    )
    db.add(row)
    db.flush()
    return row, content
