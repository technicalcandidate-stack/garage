"""
Common enums and base schemas used across the application.
"""

from enum import Enum
from typing import Optional, Any
from pydantic import BaseModel


class ErrorSeverity(str, Enum):
    """Severity levels for validation errors"""
    CRITICAL = "CRITICAL"
    ERROR = "ERROR"
    WARNING = "WARNING"
    INFO = "INFO"


class ValidationStatus(str, Enum):
    """Overall validation status"""
    VALID = "VALID"
    WARNINGS = "WARNINGS"
    ERRORS = "ERRORS"
    CRITICAL = "CRITICAL"


class RuleType(str, Enum):
    """Types of validation rules"""
    REQUIRED = "REQUIRED"
    CONDITIONAL = "CONDITIONAL"
    CROSS_FIELD = "CROSS_FIELD"
    BUSINESS_LOGIC = "BUSINESS_LOGIC"
    RED_FLAG = "RED_FLAG"
    STATE_SPECIFIC = "STATE_SPECIFIC"


class EntityType(str, Enum):
    """Business entity types"""
    INDIVIDUAL = "INDIVIDUAL"
    PARTNERSHIP = "PARTNERSHIP"
    CORPORATION = "CORPORATION"
    LLC = "LLC"
    OTHER = "OTHER"


class AutoUseCode(str, Enum):
    """Driver auto use classification"""
    A = "A"  # Personal use
    B = "B"  # Business only
    C = "C"  # Excluded


class SecurityType(str, Enum):
    """Lot security types"""
    NONE = "NONE"
    FENCE_AND_GATE = "FENCE_AND_GATE"
    POST_AND_CABLE = "POST_AND_CABLE"
    IN_BUILDING = "IN_BUILDING"
    OTHER = "OTHER"


class TitleTransferTiming(str, Enum):
    """How often titles are transferred"""
    DAILY = "DAILY"
    WEEKLY = "WEEKLY"
    OTHER = "OTHER"


class ApplicationStatus(str, Enum):
    """Application processing status"""
    DRAFT = "DRAFT"
    PENDING_EXTRACTION = "PENDING_EXTRACTION"
    EXTRACTION_FAILED = "EXTRACTION_FAILED"
    PENDING_VALIDATION = "PENDING_VALIDATION"
    VALIDATION_FAILED = "VALIDATION_FAILED"
    VALIDATION_PASSED = "VALIDATION_PASSED"
    SUBMITTED = "SUBMITTED"
    UNDER_REVIEW = "UNDER_REVIEW"
    APPROVED = "APPROVED"
    DECLINED = "DECLINED"


class BaseSchema(BaseModel):
    """Base schema with common configuration"""
    
    class Config:
        from_attributes = True
        populate_by_name = True
        use_enum_values = True


class MessageResponse(BaseModel):
    """Generic message response"""
    message: str
    success: bool = True
    data: Optional[Any] = None
