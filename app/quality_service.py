from __future__ import annotations

from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AnalysisStatus, User
from app.models_quality import (
    AIEvaluation,
    AISafetyEvent,
    EvaluationStatus,
    ReferenceStandard,
)
from app.repositories.quality import QualityRepository
from app.services import audit


def normalize_label(value: str) -> str:
    return " ".join(value.casefold().strip().split())


def create_evaluation(
    db: Session,
    *,
    doctor: User,
    analysis_id: int,
    doctor_final_diagnosis: str,
    pathology_result: str | None,
    evaluation_status: EvaluationStatus,
    doctor_comment: str | None,
    reference_standard: ReferenceStandard,
    blind_review: bool,
) -> AIEvaluation:
    repo = QualityRepository(db)
    analysis = repo.analysis_for_doctor(analysis_id, doctor.id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")
    if repo.evaluation_for_analysis(analysis_id):
        raise HTTPException(status_code=409, detail="Analysis already evaluated")
    request = repo.request_for_analysis(analysis_id)
    reference_label = pathology_result or doctor_final_diagnosis
    evaluation = AIEvaluation(
        analysis_id=analysis.id,
        clinic_id=analysis.clinic_id,
        doctor_id=doctor.id,
        ai_prediction=analysis.ai_label or "unknown",
        ai_confidence=analysis.ai_confidence,
        doctor_final_diagnosis=doctor_final_diagnosis,
        pathology_result=pathology_result,
        reference_label=reference_label,
        reference_standard=reference_standard,
        evaluation_status=evaluation_status,
        doctor_comment=doctor_comment,
        is_correct=evaluation_status == EvaluationStatus.CORRECT,
        is_partially_correct=evaluation_status == EvaluationStatus.PARTIALLY_CORRECT,
        is_dangerous=evaluation_status == EvaluationStatus.DANGEROUS,
        blind_review=blind_review,
        model_name=request.model_name if request else get_settings().active_ai_model,
        prompt_version=request.prompt_version if request else "doctor-v1",
    )
    db.add(evaluation)
    analysis.doctor_final_note = doctor_comment or doctor_final_diagnosis
    analysis.doctor_final_status = "FINAL"
    analysis.status = AnalysisStatus.REVIEWED
    if evaluation.is_dangerous:
        db.add(
            AISafetyEvent(
                ai_request_id=request.id if request else None,
                analysis_id=analysis.id,
                clinic_id=analysis.clinic_id,
                severity="HIGH",
                issue_type="DANGEROUS_DOCTOR_AI_RESPONSE",
                description=doctor_comment
                or "Doctor marked the AI response as dangerous",
                reviewed_by=doctor.id,
            )
        )
    audit(
        db,
        actor=doctor,
        action="DOCTOR_EVALUATED_AI",
        target_type="analysis",
        target_id=analysis.id,
        details={
            "evaluation_status": evaluation_status.value,
            "blind_review": blind_review,
        },
    )
    db.commit()
    db.refresh(evaluation)
    return evaluation


def _binary_counts(rows: list[AIEvaluation], label: str) -> dict[str, int]:
    tp = tn = fp = fn = 0
    for row in rows:
        prediction = normalize_label(row.ai_prediction) == label
        reference = normalize_label(row.reference_label) == label
        if prediction and reference:
            tp += 1
        elif prediction and not reference:
            fp += 1
        elif not prediction and reference:
            fn += 1
        else:
            tn += 1
    return {"tp": tp, "tn": tn, "fp": fp, "fn": fn}


def _safe_div(numerator: float, denominator: float) -> float:
    return round(numerator / denominator, 4) if denominator else 0.0


def calculate_quality_metrics(rows: list[AIEvaluation]) -> dict:
    if not rows:
        return {
            "total_evaluated": 0,
            "correct_rate": 0,
            "partial_rate": 0,
            "wrong_rate": 0,
            "dangerous_rate": 0,
            "macro_sensitivity": 0,
            "macro_specificity": 0,
            "macro_precision": 0,
            "macro_f1": 0,
            "cohens_kappa": 0,
            "false_negatives": 0,
            "false_positives": 0,
            "calibration": [],
            "by_model_prompt": [],
        }
    labels = sorted(
        {normalize_label(row.ai_prediction) for row in rows}
        | {normalize_label(row.reference_label) for row in rows}
    )
    per_label = []
    total_fn = total_fp = 0
    for label in labels:
        counts = _binary_counts(rows, label)
        sensitivity = _safe_div(counts["tp"], counts["tp"] + counts["fn"])
        specificity = _safe_div(counts["tn"], counts["tn"] + counts["fp"])
        precision = _safe_div(counts["tp"], counts["tp"] + counts["fp"])
        f1 = _safe_div(2 * precision * sensitivity, precision + sensitivity)
        total_fn += counts["fn"]
        total_fp += counts["fp"]
        per_label.append(
            {
                "label": label,
                **counts,
                "sensitivity": sensitivity,
                "specificity": specificity,
                "precision": precision,
                "f1": f1,
            }
        )
    observed = sum(
        normalize_label(row.ai_prediction) == normalize_label(row.reference_label)
        for row in rows
    ) / len(rows)
    predicted_counts = defaultdict(int)
    reference_counts = defaultdict(int)
    for row in rows:
        predicted_counts[normalize_label(row.ai_prediction)] += 1
        reference_counts[normalize_label(row.reference_label)] += 1
    expected = sum(
        predicted_counts[label] * reference_counts[label] for label in labels
    ) / (len(rows) ** 2)
    kappa = _safe_div(observed - expected, 1 - expected)

    buckets = {
        "LOW": {"min": 0, "max": 65, "total": 0, "correct": 0},
        "MEDIUM": {"min": 65, "max": 85, "total": 0, "correct": 0},
        "HIGH": {"min": 85, "max": 101, "total": 0, "correct": 0},
    }
    for row in rows:
        confidence = row.ai_confidence or 0
        name = "HIGH" if confidence >= 85 else "MEDIUM" if confidence >= 65 else "LOW"
        buckets[name]["total"] += 1
        buckets[name]["correct"] += int(row.is_correct)
    calibration = [
        {
            "bucket": name,
            "total": values["total"],
            "observed_accuracy": _safe_div(values["correct"], values["total"]),
        }
        for name, values in buckets.items()
    ]

    grouped = defaultdict(list)
    for row in rows:
        grouped[(row.model_name, row.prompt_version)].append(row)
    by_model_prompt = [
        {
            "model": key[0],
            "prompt_version": key[1],
            "total": len(group),
            "correct_rate": _safe_div(
                sum(item.is_correct for item in group), len(group)
            ),
            "dangerous_rate": _safe_div(
                sum(item.is_dangerous for item in group), len(group)
            ),
        }
        for key, group in grouped.items()
    ]
    return {
        "total_evaluated": len(rows),
        "correct_rate": _safe_div(sum(row.is_correct for row in rows), len(rows)),
        "partial_rate": _safe_div(
            sum(row.is_partially_correct for row in rows), len(rows)
        ),
        "wrong_rate": _safe_div(
            sum(row.evaluation_status == EvaluationStatus.WRONG for row in rows),
            len(rows),
        ),
        "dangerous_rate": _safe_div(sum(row.is_dangerous for row in rows), len(rows)),
        "macro_sensitivity": round(
            sum(item["sensitivity"] for item in per_label) / len(per_label), 4
        ),
        "macro_specificity": round(
            sum(item["specificity"] for item in per_label) / len(per_label), 4
        ),
        "macro_precision": round(
            sum(item["precision"] for item in per_label) / len(per_label), 4
        ),
        "macro_f1": round(sum(item["f1"] for item in per_label) / len(per_label), 4),
        "cohens_kappa": kappa,
        "false_negatives": total_fn,
        "false_positives": total_fp,
        "per_label": per_label,
        "calibration": calibration,
        "by_model_prompt": by_model_prompt,
    }
