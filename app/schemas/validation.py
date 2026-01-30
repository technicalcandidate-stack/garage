"""
Pydantic schemas for validation results and rules.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import (
    BaseSchema,
    ErrorSeverity,
    ValidationStatus,
    RuleType,
)


class ValidationErrorSchema(BaseSchema):
    """Single validation error with all display information"""
    
    rule_id: str = Field(..., description="Unique rule identifier")
    severity: ErrorSeverity = Field(..., description="Error severity level")
    field_path: str = Field(..., description="Path to the field with error")
    question_reference: Optional[str] = Field(None, description="Form question reference (e.g., 'Q32')")
    page_number: Optional[int] = Field(None, ge=1, le=13, description="PDF page number")
    
    error_message: str = Field(..., description="Human-readable error message")
    insurance_context: Optional[str] = Field(None, description="Why this matters for underwriting")
    suggestion: Optional[str] = Field(None, description="How to fix the issue")
    
    requires_supplemental: Optional[str] = Field(None, description="Required supplemental form ID")
    is_red_flag: bool = Field(False, description="Critical underwriting concern")
    
    # UI actions
    actions: Dict[str, bool] = Field(
        default_factory=lambda: {
            "go_to_field": True,
            "add_explanation": False,
            "attach_document": False,
            "acknowledge": False,
            "escalate": False,
        },
        description="Available UI actions for this error",
    )


class ValidationSummary(BaseSchema):
    """Summary statistics for validation results"""
    
    critical_count: int = Field(0, ge=0, description="Number of critical errors")
    error_count: int = Field(0, ge=0, description="Number of errors")
    warning_count: int = Field(0, ge=0, description="Number of warnings")
    info_count: int = Field(0, ge=0, description="Number of info messages")
    total_fields: int = Field(0, ge=0, description="Total fields in application")
    validated_fields: int = Field(0, ge=0, description="Fields with values")
    missing_fields: int = Field(0, ge=0, description="Required fields missing")
    invalid_fields: int = Field(0, ge=0, description="Fields with invalid values")
    
    @property
    def total_issues(self) -> int:
        return self.critical_count + self.error_count + self.warning_count + self.info_count


class ValidationResultSchema(BaseSchema):
    """Complete validation result"""
    
    id: Optional[UUID] = Field(None, description="Validation result ID")
    application_id: str = Field(..., description="Application being validated")
    validated_at: datetime = Field(..., description="When validation was performed")
    overall_status: ValidationStatus = Field(..., description="Overall validation status")
    submission_ready: bool = Field(..., description="Can application be submitted")
    
    summary: ValidationSummary = Field(..., description="Summary statistics")
    
    errors: Dict[str, List[ValidationErrorSchema]] = Field(
        default_factory=lambda: {
            "critical": [],
            "errors": [],
            "warnings": [],
            "info": [],
        },
        description="Errors grouped by severity",
    )
    
    errors_by_section: Dict[str, List[ValidationErrorSchema]] = Field(
        default_factory=dict,
        description="Errors grouped by form section",
    )
    
    required_supplementals: List[str] = Field(
        default_factory=list,
        description="Required supplemental form IDs",
    )
    
    red_flags: List[ValidationErrorSchema] = Field(
        default_factory=list,
        description="Critical underwriting concerns",
    )


class ValidationRuleSchema(BaseSchema):
    """Validation rule definition"""
    
    id: Optional[UUID] = None
    rule_id: str = Field(..., description="Unique rule identifier")
    name: str = Field(..., description="Human-readable rule name")
    description: Optional[str] = None
    
    question_reference: Optional[str] = Field(None, description="Form question reference")
    field_path: str = Field(..., description="Path to field being validated")
    rule_type: RuleType = Field(..., description="Type of validation rule")
    severity: ErrorSeverity = Field(..., description="Error severity if rule fails")
    
    conditions: Dict[str, Any] = Field(default_factory=dict, description="Rule logic as JSON")
    
    error_message: str = Field(..., description="Error message if rule fails")
    insurance_context: Optional[str] = Field(None, description="Underwriting context")
    suggestion: Optional[str] = Field(None, description="How to fix")
    
    requires_supplemental: Optional[str] = None
    applicable_states: Optional[List[str]] = None
    excluded_states: Optional[List[str]] = None
    
    is_active: bool = Field(True, description="Rule is currently active")
    version: int = Field(1, ge=1, description="Rule version number")


class ValidationRuleCreate(BaseModel):
    """Schema for creating a new validation rule"""
    
    rule_id: str
    name: str
    description: Optional[str] = None
    question_reference: Optional[str] = None
    field_path: str
    rule_type: RuleType
    severity: ErrorSeverity
    conditions: Dict[str, Any] = Field(default_factory=dict)
    error_message: str
    insurance_context: Optional[str] = None
    suggestion: Optional[str] = None
    requires_supplemental: Optional[str] = None
    applicable_states: Optional[List[str]] = None
    excluded_states: Optional[List[str]] = None


class ValidateRequest(BaseModel):
    """Request to validate an application"""
    
    application_id: Optional[str] = Field(None, description="ID of existing application")
    application_data: Optional[Dict[str, Any]] = Field(None, description="Application data to validate")
    
    def model_post_init(self, __context: Any) -> None:
        if not self.application_id and not self.application_data:
            raise ValueError("Either application_id or application_data is required")


class AcknowledgeErrorRequest(BaseModel):
    """Request to acknowledge validation warnings"""
    
    application_id: str = Field(..., description="Application ID")
    error_rule_ids: List[str] = Field(..., min_length=1, description="Rule IDs to acknowledge")
    acknowledged_by: str = Field(..., description="Who is acknowledging")
    notes: Optional[str] = Field(None, description="Acknowledgment notes")


class AcknowledgeErrorResponse(BaseModel):
    """Response for acknowledgment request"""
    
    acknowledged_count: int
    status: str = "success"
