"""Request/response schemas for auth, vehicles, inspections, images and reports.

Request models forbid unknown fields (``ApiModel``), so a client can never set server-owned
attributes such as ``role``, ``owner_user_id`` or storage keys.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, field_validator

from app.core.passwords import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH
from app.models.enums import (
    ImageStatus,
    InferenceRunStatus,
    InspectionStatus,
    UserRole,
    ViewAngle,
)
from app.schemas.common import ApiModel

__all__ = ["PASSWORD_MAX_LENGTH", "PASSWORD_MIN_LENGTH"]

# Deliberately simple syntax check; deliverability would be verified by email confirmation.
Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
# Length is validated by the password policy (app.core.passwords) to give a clear message.
NewPassword = Annotated[str, StringConstraints(min_length=1, max_length=1024)]
AnyPassword = Annotated[str, StringConstraints(min_length=1, max_length=1024)]


def _lower(value: str) -> str:
    return value.lower()


# --------------------------------------------------------------------------- auth
class RegisterRequest(ApiModel):
    email: Email
    password: NewPassword
    full_name: FullName

    _email_lower = field_validator("email")(_lower)


class LoginRequest(ApiModel):
    email: Email
    password: AnyPassword

    _email_lower = field_validator("email")(_lower)


class ProfileUpdate(ApiModel):
    full_name: FullName


class PasswordChangeRequest(ApiModel):
    current_password: AnyPassword
    new_password: NewPassword


class AccountDeleteRequest(ApiModel):
    password: AnyPassword


class UserRead(ApiModel):
    id: uuid.UUID
    email: str
    full_name: str | None
    role: UserRole
    created_at: datetime


class SessionResponse(ApiModel):
    """Returned by register, login, refresh and ``GET /auth/me``.

    ``csrf_token`` must be sent back in the ``X-CSRF-Token`` header of state-changing
    requests. It is bound to the session and is not a credential on its own.
    """

    user: UserRead
    csrf_token: str
    access_expires_at: datetime
    session_expires_at: datetime


# --------------------------------------------------------------------------- vehicles
BodyType = Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]
Nickname = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]
ModelYear = Annotated[int, Field(ge=1886, le=2100)]


class VehicleCreate(ApiModel):
    # Optional client-generated id makes creation idempotent across retries.
    id: uuid.UUID | None = None
    make: ShortText | None = None
    model: ShortText | None = None
    year: ModelYear | None = None
    body_type: BodyType | None = None
    nickname: Nickname | None = None


class VehicleUpdate(ApiModel):
    make: ShortText | None = None
    model: ShortText | None = None
    year: ModelYear | None = None
    body_type: BodyType | None = None
    nickname: Nickname | None = None


class VehicleRead(ApiModel):
    id: uuid.UUID
    make: str | None
    model: str | None
    year: int | None
    body_type: str | None
    nickname: str | None
    created_at: datetime
    updated_at: datetime
    inspection_count: int = 0


class VehicleList(ApiModel):
    items: list[VehicleRead]
    total: int


# --------------------------------------------------------------------------- inspections
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Notes = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]


class InspectionCreate(ApiModel):
    # Optional client-generated id makes creation idempotent across automatic retries.
    id: uuid.UUID | None = None
    title: Title | None = None
    notes: Notes | None = None
    vehicle_id: uuid.UUID | None = None
    # Inline vehicle details create a new saved vehicle in the same transaction.
    vehicle: VehicleCreate | None = None


class InspectionUpdate(ApiModel):
    title: Title | None = None
    notes: Notes | None = None
    vehicle_id: uuid.UUID | None = None
    # Only the user-controlled lifecycle states. "archived" is reserved.
    status: Literal["draft", "ready"] | None = None


class InspectionImageRead(ApiModel):
    id: uuid.UUID
    original_filename: str
    content_type: str
    width: int
    height: int
    size_bytes: int
    sha256: str
    declared_view: ViewAngle | None
    status: ImageStatus
    uploaded_at: datetime
    # Relative API paths (never filesystem paths). Both require the owner's session.
    content_url: str
    thumbnail_url: str | None


class InspectionImageList(ApiModel):
    items: list[InspectionImageRead]
    total: int
    max_images: int


class InspectionRead(ApiModel):
    id: uuid.UUID
    title: str
    notes: str | None
    status: InspectionStatus
    vehicle_id: uuid.UUID | None
    vehicle: VehicleRead | None = None
    created_at: datetime
    updated_at: datetime
    image_count: int = 0
    images: list[InspectionImageRead] = Field(default_factory=list)
    # Always null until an inference worker exists (no inference_runs rows are created).
    latest_run_status: InferenceRunStatus | None = None
    max_images: int


class InspectionSummary(ApiModel):
    id: uuid.UUID
    title: str
    status: InspectionStatus
    vehicle: VehicleRead | None
    image_count: int
    cover_image_id: uuid.UUID | None
    cover_thumbnail_url: str | None
    created_at: datetime
    updated_at: datetime


class InspectionPage(ApiModel):
    items: list[InspectionSummary]
    total: int
    page: int
    page_size: int
    pages: int


class InspectionStats(ApiModel):
    total: int
    draft: int
    ready: int
    archived: int
    images: int
    vehicles: int
    # Inspections by the state of their latest analysis.
    analyses_in_progress: int
    analyses_completed: int  # includes those where some photos failed
    analyses_failed: int


class DeletionReport(ApiModel):
    """Result of deleting an inspection, image or account.

    ``pending_cleanup_files`` > 0 means the database change was committed but some stored
    files could not be removed; ``python -m app.cli storage orphans --delete`` removes them.
    """

    id: uuid.UUID
    removed_files: int
    pending_cleanup_files: int


# --------------------------------------------------------------------------- reports
class ReportRead(ApiModel):
    id: uuid.UUID
    inspection_id: uuid.UUID
    inference_run_id: uuid.UUID
    version: int
    generated_at: datetime
    pdf_url: str


class ReportList(ApiModel):
    items: list[ReportRead]
    total: int
