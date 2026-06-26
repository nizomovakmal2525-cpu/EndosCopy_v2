from __future__ import annotations

from pydantic import BaseModel, Field

from app.models_quality import EvaluationStatus, ReferenceStandard


class EvaluationCreate(BaseModel):
    doctor_final_diagnosis: str = Field(min_length=2, max_length=255)
    pathology_result: str | None = None
    evaluation_status: EvaluationStatus
    doctor_comment: str | None = None
    reference_standard: ReferenceStandard = ReferenceStandard.DOCTOR
    blind_review: bool = False


class KnowledgeCreate(BaseModel):
    clinic_id: int | None = None
    title: str = Field(min_length=3, max_length=255)
    content: str = Field(min_length=20)
    disease_group: str | None = None
    source_name: str = Field(min_length=2, max_length=255)
    source_url: str | None = None
    version: str = Field(min_length=1, max_length=30)


class GoldCaseCreate(BaseModel):
    image_id: int
    clinic_id: int | None = None
    reference_label: str = Field(min_length=2, max_length=255)
    reference_standard: ReferenceStandard
    pathology_result: str | None = None
    expert_count: int = Field(default=1, ge=1, le=20)
    notes: str | None = None
