"""Explicit status vocabularies shared by ORM models and API schemas.

Every "maybe absent" output has a status, so a NULL value is never left to interpretation.
"""

from __future__ import annotations

from enum import StrEnum


class UserRole(StrEnum):
    USER = "user"
    ADMIN = "admin"


class InspectionStatus(StrEnum):
    DRAFT = "draft"
    READY = "ready"
    ARCHIVED = "archived"


class ImageStatus(StrEnum):
    UPLOADED = "uploaded"
    VALIDATED = "validated"
    REJECTED = "rejected"


class ViewAngle(StrEnum):
    """Optional user hint; mirrors ``frontend/src/features/inspections/constants.ts``."""

    FRONT = "front"
    FRONT_LEFT = "front_left"
    FRONT_RIGHT = "front_right"
    LEFT = "left"
    RIGHT = "right"
    REAR = "rear"
    REAR_LEFT = "rear_left"
    REAR_RIGHT = "rear_right"
    CLOSE_UP = "close_up"


class ModelTask(StrEnum):
    PART_SEGMENTATION = "part_segmentation"
    DAMAGE_SEGMENTATION = "damage_segmentation"
    ASSOCIATION_CONFIG = "association_config"
    SEVERITY_CONFIG = "severity_config"
    COST_REGRESSION = "cost_regression"


class ModelVersionStatus(StrEnum):
    REGISTERED = "registered"
    ACTIVE = "active"
    RETIRED = "retired"


class InferenceRunStatus(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    PARTIALLY_COMPLETED = "partially_completed"
    FAILED = "failed"


class ImageAnalysisStatus(StrEnum):
    PENDING = "pending"
    PROCESSED = "processed"
    FAILED = "failed"


class AssociationStatus(StrEnum):
    ASSIGNED = "assigned"
    AMBIGUOUS = "ambiguous"
    UNASSIGNED = "unassigned"


class SeverityStatus(StrEnum):
    ASSESSED = "assessed"
    UNCALIBRATED = "uncalibrated"
    NOT_ASSESSABLE = "not_assessable"


class SeverityCategory(StrEnum):
    """Only assigned when a severity configuration is active."""

    MINOR = "minor"
    MODERATE = "moderate"
    SEVERE = "severe"


class CostStatus(StrEnum):
    ESTIMATED = "estimated"
    MODEL_UNAVAILABLE = "model_unavailable"
    NOT_ESTIMABLE = "not_estimable"
