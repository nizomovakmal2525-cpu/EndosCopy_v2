from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models import AnalysisStatus, EntityStatus, RiskLevel, Role, TicketStatus


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginRequest(BaseModel):
    username: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=8, max_length=256)
    mfa_code: str | None = Field(default=None, min_length=6, max_length=8)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    force_password_change: bool
    role: Role


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=12, max_length=256)


class RefreshRequest(BaseModel):
    refresh_token: str


class MFAConfirmRequest(BaseModel):
    secret: str
    code: str


class ConsentRequest(BaseModel):
    consent_type: str
    version: str
    accepted: bool


class ClinicCreate(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    address: str | None = None
    phone: str | None = None
    email: EmailStr | None = None


class ClinicUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=255)
    address: str | None = None
    phone: str | None = None
    email: EmailStr | None = None
    status: EntityStatus | None = None


class ClinicOut(ORMModel):
    id: int
    name: str
    address: str | None
    phone: str | None
    email: str | None
    status: EntityStatus
    created_at: datetime


class AccountCreate(BaseModel):
    username: str = Field(min_length=3, max_length=100, pattern=r"^[A-Za-z0-9_.-]+$")
    full_name: str = Field(min_length=2, max_length=255)
    email: EmailStr | None = None
    phone: str | None = None
    temporary_password: str | None = Field(default=None, min_length=12, max_length=256)
    external_id: str | None = None


class DoctorCreate(AccountCreate):
    speciality: str | None = None
    license_number: str | None = None
    experience_years: int | None = Field(default=None, ge=0, le=80)


class PatientCreate(AccountCreate):
    diagnosis_group: str | None = None
    treatment_started_at: date | None = None


class AccountCreated(BaseModel):
    id: int
    username: str
    role: Role
    temporary_password: str
    password_expires_at: datetime


class UserOut(ORMModel):
    id: int
    clinic_id: int | None
    username: str
    full_name: str
    email: str | None
    phone: str | None
    role: Role
    status: EntityStatus
    force_password_change: bool
    external_id: str | None
    created_at: datetime


class StatusUpdate(BaseModel):
    status: EntityStatus


class PasswordReset(BaseModel):
    temporary_password: str | None = Field(default=None, min_length=12, max_length=256)


class ChatMessageCreate(BaseModel):
    message: str = Field(min_length=1, max_length=10000)


class ChatMessageOut(BaseModel):
    id: int
    sender_id: int
    message: str
    urgency: RiskLevel
    read_at: datetime | None
    created_at: datetime


class PatientAdviceRequest(BaseModel):
    question: str = Field(min_length=3, max_length=5000)


class PatientAdviceResponse(BaseModel):
    answer: str
    urgency: RiskLevel
    safe_next_steps: list[str]
    doctor_disclaimer: str
    doctor_notified: bool


class AnalysisOut(ORMModel):
    id: int
    clinic_id: int
    doctor_id: int
    patient_id: int
    status: AnalysisStatus
    ai_label: str | None
    ai_confidence: float | None
    ai_result: dict | None
    risk_level: RiskLevel | None
    doctor_final_note: str | None
    doctor_final_status: str
    failure_reason: str | None
    created_at: datetime


class AnalysisReviewRequest(BaseModel):
    useful: bool | None = None
    correction: str | None = None
    final_risk_level: RiskLevel | None = None
    doctor_final_note: str = Field(min_length=3)


class AppointmentCreate(BaseModel):
    patient_id: int
    title: str = Field(min_length=2, max_length=255)
    scheduled_at: datetime
    notes: str | None = None


class AppointmentOut(ORMModel):
    id: int
    doctor_id: int
    patient_id: int
    title: str
    scheduled_at: datetime
    status: str
    notes: str | None


class TreatmentPlanCreate(BaseModel):
    patient_id: int
    title: str = Field(min_length=2, max_length=255)
    content: str = Field(min_length=3)
    starts_on: date | None = None
    ends_on: date | None = None


class TreatmentPlanOut(ORMModel):
    id: int
    doctor_id: int
    patient_id: int
    title: str
    content: str
    status: str
    starts_on: date | None
    ends_on: date | None


class TicketCreate(BaseModel):
    type: str = Field(min_length=2, max_length=50)
    title: str = Field(min_length=2, max_length=255)
    message: str = Field(min_length=3, max_length=10000)


class TicketReply(BaseModel):
    reply: str = Field(min_length=3, max_length=10000)
    status: TicketStatus = TicketStatus.IN_PROGRESS


class TicketOut(BaseModel):
    id: int
    user_id: int
    type: str
    title: str
    message: str
    reply: str
    status: TicketStatus
    created_at: datetime


class NewsCreate(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    slug: str = Field(min_length=3, max_length=255, pattern=r"^[a-z0-9-]+$")
    summary: str | None = None
    body: str = Field(min_length=3)
    scope: str = "GLOBAL"
    clinic_id: int | None = None
    target_role: str = "ALL"
    status: str = "DRAFT"


class NewsOut(ORMModel):
    id: int
    clinic_id: int | None
    title: str
    slug: str
    summary: str | None
    body: str
    scope: str
    target_role: str
    status: str
    published_at: datetime | None


class IntegrationSettingsUpdate(BaseModel):
    mode: str = "STANDALONE"
    api_enabled: bool = False
    webhook_url: str | None = None
    allowed_ips: list[str] = Field(default_factory=list)


class APIKeyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    scopes: list[str]
    expires_at: datetime | None = None


class APIKeyCreated(BaseModel):
    id: int
    api_key: str
    key_prefix: str
    scopes: list[str]


class FeatureUpdate(BaseModel):
    feature_name: str
    enabled: bool


class ExternalPatientCreate(BaseModel):
    external_patient_id: str
    external_doctor_id: str
    full_name: str
    phone: str | None = None
    username: str


class DashboardStats(BaseModel):
    totals: dict[str, int | float]
    recent_activity: list[dict]
