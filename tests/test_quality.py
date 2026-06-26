from __future__ import annotations

from app.models_quality import AIEvaluation, EvaluationStatus, ReferenceStandard
from app.quality_service import calculate_quality_metrics


def row(prediction, reference, status, confidence=90):
    return AIEvaluation(
        analysis_id=1,
        clinic_id=1,
        doctor_id=1,
        ai_prediction=prediction,
        ai_confidence=confidence,
        doctor_final_diagnosis=reference,
        reference_label=reference,
        reference_standard=ReferenceStandard.DOCTOR,
        evaluation_status=status,
        is_correct=status == EvaluationStatus.CORRECT,
        is_partially_correct=status == EvaluationStatus.PARTIALLY_CORRECT,
        is_dangerous=status == EvaluationStatus.DANGEROUS,
        blind_review=True,
        model_name="model-a",
        prompt_version="doctor-v1",
    )


def test_quality_metrics_include_clinical_measures():
    rows = [
        row("ulcer", "ulcer", EvaluationStatus.CORRECT, 92),
        row("normal", "ulcer", EvaluationStatus.WRONG, 88),
        row("polyp", "normal", EvaluationStatus.DANGEROUS, 91),
        row("normal", "normal", EvaluationStatus.CORRECT, 80),
    ]
    metrics = calculate_quality_metrics(rows)
    assert metrics["total_evaluated"] == 4
    assert metrics["false_negatives"] > 0
    assert metrics["false_positives"] > 0
    assert "cohens_kappa" in metrics
    assert len(metrics["calibration"]) == 3
    assert metrics["dangerous_rate"] == 0.25
