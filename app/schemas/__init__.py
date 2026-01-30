"""Pydantic schemas module"""

from app.schemas.common import ErrorSeverity, ValidationStatus, RuleType
from app.schemas.application import (
    GarageApplicationSchema,
    GarageApplicationCreate,
    GarageApplicationUpdate,
    GarageApplicationResponse,
    ApplicantSchema,
    DriverSchema,
    LocationSchema,
)
from app.schemas.validation import (
    ValidationErrorSchema,
    ValidationSummary,
    ValidationResultSchema,
    ValidationRuleSchema,
    ValidateRequest,
    AcknowledgeErrorRequest,
)
from app.schemas.extraction import (
    ExtractionJobStatus,
    ExtractionRequest,
    ExtractionResult,
)

__all__ = [
    # Common
    "ErrorSeverity",
    "ValidationStatus",
    "RuleType",
    # Application
    "GarageApplicationSchema",
    "GarageApplicationCreate",
    "GarageApplicationUpdate",
    "GarageApplicationResponse",
    "ApplicantSchema",
    "DriverSchema",
    "LocationSchema",
    # Validation
    "ValidationErrorSchema",
    "ValidationSummary",
    "ValidationResultSchema",
    "ValidationRuleSchema",
    "ValidateRequest",
    "AcknowledgeErrorRequest",
    # Extraction
    "ExtractionJobStatus",
    "ExtractionRequest",
    "ExtractionResult",
]
