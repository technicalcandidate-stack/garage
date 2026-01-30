"""
SQLAlchemy models for validation rules and results.
"""

import enum

from sqlalchemy import (
    Column, String, Integer, Boolean, Text,
    ForeignKey, Enum, JSON, DateTime
)
from sqlalchemy.orm import relationship

from app.models.base import Base, GUID


class RuleType(str, enum.Enum):
    """Types of validation rules"""
    REQUIRED = "REQUIRED"
    CONDITIONAL = "CONDITIONAL"
    CROSS_FIELD = "CROSS_FIELD"
    BUSINESS_LOGIC = "BUSINESS_LOGIC"
    RED_FLAG = "RED_FLAG"
    STATE_SPECIFIC = "STATE_SPECIFIC"


class ErrorSeverity(str, enum.Enum):
    """Severity levels for validation errors"""
    CRITICAL = "CRITICAL"
    ERROR = "ERROR"
    WARNING = "WARNING"
    INFO = "INFO"


class ValidationStatus(str, enum.Enum):
    """Overall validation status"""
    VALID = "VALID"
    WARNINGS = "WARNINGS"
    ERRORS = "ERRORS"
    CRITICAL = "CRITICAL"


class ValidationRule(Base):
    """
    Configurable validation rules.
    
    Rules can be managed via API or admin interface,
    allowing non-code updates to validation logic.
    """
    
    __tablename__ = "validation_rules"
    
    # Rule identification
    rule_id = Column(String(100), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text)
    
    # Rule configuration
    question_reference = Column(String(50))  # e.g., "Q32", "Applicant Info"
    field_path = Column(String(255), nullable=False)  # e.g., "applicant.business_trade_name"
    rule_type = Column(Enum(RuleType), nullable=False)
    severity = Column(Enum(ErrorSeverity), nullable=False)
    
    # Rule logic (JSON-based conditions)
    conditions = Column(JSON, default=dict)
    
    # Error output
    error_message = Column(Text, nullable=False)
    insurance_context = Column(Text)  # Why this matters for underwriting
    suggestion = Column(Text)  # How to fix
    
    # Supplemental form trigger
    requires_supplemental = Column(String(100))  # Form ID if applicable
    
    # State-specific applicability
    applicable_states = Column(JSON)  # List of state codes, if null applies to all
    excluded_states = Column(JSON)  # List of state codes to exclude
    
    # Status
    is_active = Column(Boolean, default=True, index=True)
    version = Column(Integer, default=1)
    
    def __repr__(self) -> str:
        return f"<ValidationRule(rule_id={self.rule_id}, severity={self.severity})>"


class ValidationResult(Base):
    """
    Stores validation results for an application.
    
    Multiple results may exist for an application as it's validated
    multiple times during the submission process.
    """
    
    __tablename__ = "validation_results"
    
    application_id = Column(
        GUID(),
        ForeignKey("applications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    
    # Validation timestamp (created_at from base class)
    overall_status = Column(Enum(ValidationStatus), nullable=False)
    
    # Error counts
    critical_count = Column(Integer, default=0)
    error_count = Column(Integer, default=0)
    warning_count = Column(Integer, default=0)
    info_count = Column(Integer, default=0)
    
    # Required supplemental forms
    required_supplementals = Column(JSON, default=list)  # List of supplemental form IDs
    
    # Validation metadata
    validation_version = Column(String(50))  # Version of validation engine used
    
    # Relationships
    application = relationship("Application", back_populates="validation_results")
    errors = relationship(
        "ValidationError",
        back_populates="validation_result",
        cascade="all, delete-orphan",
    )
    
    @property
    def submission_ready(self) -> bool:
        """Check if application can be submitted"""
        return self.critical_count == 0 and self.error_count == 0
    
    def __repr__(self) -> str:
        return f"<ValidationResult(id={self.id}, status={self.overall_status})>"


class ValidationError(Base):
    """
    Individual validation error/warning.
    
    Linked to a validation result with all details needed for UI display.
    """
    
    __tablename__ = "validation_errors"
    
    validation_result_id = Column(
        GUID(),
        ForeignKey("validation_results.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    
    # Error details
    rule_id = Column(String(100), nullable=False)
    severity = Column(Enum(ErrorSeverity), nullable=False, index=True)
    field_path = Column(String(255), nullable=False)
    question_reference = Column(String(50))
    page_number = Column(Integer)
    
    # Messages
    error_message = Column(Text, nullable=False)
    insurance_context = Column(Text)
    suggestion = Column(Text)
    
    # Metadata
    requires_supplemental = Column(String(100))
    is_red_flag = Column(Boolean, default=False, index=True)
    
    # Acknowledgment (for warnings that can be acknowledged)
    acknowledged = Column(Boolean, default=False)
    acknowledged_by = Column(String(255))
    acknowledged_at = Column(DateTime)
    acknowledgment_notes = Column(Text)
    
    # Relationship
    validation_result = relationship("ValidationResult", back_populates="errors")
    
    def __repr__(self) -> str:
        return f"<ValidationError(rule_id={self.rule_id}, severity={self.severity})>"
