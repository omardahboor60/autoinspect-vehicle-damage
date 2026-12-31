"""ORM models. Importing this package registers every table on ``Base.metadata``."""

from app.models.identity import AuthSession, User
from app.models.inference import (
    DamageDetection,
    DamagePartAssociation,
    ImageAnalysis,
    InferenceRun,
    PartSegment,
    RepairCostEstimate,
    SeverityAssessment,
)
from app.models.inspection import Inspection, InspectionImage, Vehicle
from app.models.registry import ModelVersion
from app.models.report import InspectionReport

__all__ = [
    "AuthSession",
    "DamageDetection",
    "DamagePartAssociation",
    "ImageAnalysis",
    "InferenceRun",
    "Inspection",
    "InspectionImage",
    "InspectionReport",
    "ModelVersion",
    "PartSegment",
    "RepairCostEstimate",
    "SeverityAssessment",
    "User",
    "Vehicle",
]
