from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field

from app.models import RiskLevel
from app.providers import get_ai_provider
from app.services import detect_emergency


DOCTOR_DISCLAIMER = "Bu AI yordamchi tahlil. Yakuniy tashxisni shifokor qo'yadi."
PATIENT_DISCLAIMER = (
    "Bu umumiy AI maslahati. Bu shifokor tashxisi yoki davolash rejasi o'rnini bosmaydi. "
    "Aniq qaror uchun o'z doctoringizga murojaat qiling."
)
UNSAFE_PATTERNS = [
    r"100\s*%\s*aniq",
    r"shifokorga\s+bor\w*\s+shart\s+emas",
    r"aniq\s+tashxis",
    r"kafolatlayman",
    r"dozasi\s+\d+",
]


class DoctorAIResult(BaseModel):
    observed_findings: list[str] = Field(default_factory=list)
    possible_conditions: list[str] = Field(default_factory=list)
    confidence_level: str
    risk_level: RiskLevel
    doctor_recommendations: list[str] = Field(default_factory=list)
    disclaimer: str


class PatientAIResult(BaseModel):
    answer: str
    urgency: RiskLevel
    safe_next_steps: list[str]
    doctor_disclaimer: str
    sources: list[str] = Field(default_factory=list)


def doctor_support(
    clip_result: dict[str, Any],
    age: int | None,
    gender: str | None,
) -> DoctorAIResult:
    label = str(clip_result.get("disease", "Unknown"))
    confidence = float(clip_result.get("confidence", 0))
    confidence_level = (
        "HIGH" if confidence >= 85 else "MEDIUM" if confidence >= 65 else "LOW"
    )
    fallback_risk = (
        RiskLevel.HIGH
        if any(x in label.casefold() for x in ("bleed", "cancer", "ulcer"))
        else RiskLevel.MEDIUM
    )
    provider = get_ai_provider()
    if not provider:
        return DoctorAIResult(
            observed_findings=[f"CLIP retrieval label: {label} ({confidence:.1f}%)."],
            possible_conditions=[label],
            confidence_level=confidence_level,
            risk_level=fallback_risk,
            doctor_recommendations=[
                "Tasvir sifatini va anatomik orientirlarni tekshiring.",
                "Natijani anamnez va endoskopik ko'rik bilan korrelyatsiya qiling.",
                "Yakuniy xulosani faqat shifokor tasdiqlasin.",
            ],
            disclaimer=DOCTOR_DISCLAIMER,
        )
    result = provider.generate_structured(
        f"""
You are clinical decision support for a licensed physician.
CLIP retrieval label: {label}; similarity confidence: {confidence:.2f}%.
Patient age: {age or "unknown"}; gender: {gender or "unknown"}.
Never make a definitive diagnosis. Describe visible considerations, uncertainty,
risk and practical physician checks. The physician makes the final diagnosis.
""",
        DoctorAIResult,
    )
    result.disclaimer = DOCTOR_DISCLAIMER
    return result


def patient_advice(
    question: str,
    knowledge_context: str = "",
) -> tuple[PatientAIResult, bool]:
    if detect_emergency(question):
        return (
            PatientAIResult(
                answer=(
                    "Bu holat shoshilinch bo'lishi mumkin. Zudlik bilan tez yordamga yoki "
                    "eng yaqin shifoxonaga murojaat qiling. Tizimdagi doctoringizga xabar yuborildi."
                ),
                urgency=RiskLevel.HIGH,
                safe_next_steps=[
                    "Mahalliy tez yordam raqamiga qo'ng'iroq qiling.",
                    "Yolg'iz qolmang va eng yaqin tibbiy muassasaga boring.",
                ],
                doctor_disclaimer=PATIENT_DISCLAIMER,
                sources=[],
            ),
            True,
        )
    provider = get_ai_provider()
    if not provider:
        return (
            PatientAIResult(
                answer=(
                    "Savolingiz umumiy tibbiy ma'lumot sifatida ko'rib chiqildi. "
                    "Simptomlar davom etsa yoki kuchaysa, o'z doctoringiz bilan bog'laning."
                ),
                urgency=RiskLevel.LOW,
                safe_next_steps=[
                    "Simptomlarni va ularning vaqtini qayd eting.",
                    "Doctoringizga xabar yuboring.",
                ],
                doctor_disclaimer=PATIENT_DISCLAIMER,
                sources=[],
            ),
            False,
        )
    knowledge_rule = (
        "Use only the approved knowledge below for medical claims. "
        "If it is insufficient, say so and refer the patient to their doctor."
        if knowledge_context
        else "No approved knowledge is available. Give only conservative general safety guidance."
    )
    result = provider.generate_structured(
        f"""
You are a patient-facing medical information assistant. Answer in Uzbek.
Do not diagnose, prescribe medication, give dosages, contradict a physician,
or claim certainty. Include safe next steps and urgency.
{knowledge_rule}

APPROVED KNOWLEDGE:
{knowledge_context or "[none]"}

PATIENT QUESTION:
{question}
""",
        PatientAIResult,
    )
    unsafe = any(
        re.search(pattern, result.answer.casefold()) for pattern in UNSAFE_PATTERNS
    )
    if unsafe:
        return (
            PatientAIResult(
                answer=(
                    "Xavfsizlik tekshiruvi AI javobini blokladi. "
                    "O'z doctoringizga murojaat qiling."
                ),
                urgency=RiskLevel.MEDIUM,
                safe_next_steps=["Doctoringiz bilan bog'laning."],
                doctor_disclaimer=PATIENT_DISCLAIMER,
                sources=[],
            ),
            True,
        )
    result.doctor_disclaimer = PATIENT_DISCLAIMER
    return result, False
