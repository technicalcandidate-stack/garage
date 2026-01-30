"""
Pydantic schemas for PDF extraction service.
"""

from datetime import datetime
from enum import Enum
from typing import Optional, Dict, Any, List

from pydantic import BaseModel, Field


class ExtractionStatus(str, Enum):
    """PDF extraction job status"""
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class ExtractionRequest(BaseModel):
    """Request to extract data from PDF"""
    
    pdf_url: Optional[str] = Field(None, description="URL of PDF to extract")
    # File upload handled separately via UploadFile


class ExtractionJobStatus(BaseModel):
    """Status of an extraction job"""
    
    job_id: str = Field(..., description="Unique job identifier")
    status: ExtractionStatus = Field(..., description="Current job status")
    created_at: datetime = Field(..., description="When job was created")
    completed_at: Optional[datetime] = Field(None, description="When job completed")
    error: Optional[str] = Field(None, description="Error message if failed")
    progress: Optional[int] = Field(None, ge=0, le=100, description="Progress percentage")


class ExtractedField(BaseModel):
    """Single extracted field from PDF"""
    
    field_name: str
    value: Any
    confidence: float = Field(..., ge=0, le=1, description="Extraction confidence score")
    page_number: Optional[int] = None
    bounding_box: Optional[Dict[str, float]] = None  # x, y, width, height


class ExtractedDriver(BaseModel):
    """Extracted driver from driver table"""
    
    location_number: Optional[int] = None
    name: Optional[str] = None
    date_of_birth: Optional[str] = None
    driver_license_number: Optional[str] = None
    license_state: Optional[str] = None
    has_cdl: Optional[bool] = None
    auto_use_code: Optional[str] = None
    has_personal_auto_policy: Optional[bool] = None
    violations_accidents: Optional[str] = None
    employment_type: Optional[str] = None
    status_code: Optional[int] = None
    confidence: float = Field(0.0, ge=0, le=1)


class ExtractedOperationBreakdown(BaseModel):
    """Extracted operation breakdown row"""
    
    operation_type: str
    repair_pct: Optional[float] = None
    sales_pct: Optional[float] = None
    confidence: float = Field(0.0, ge=0, le=1)


class ExtractionResult(BaseModel):
    """Complete extraction result"""
    
    job_id: str
    status: ExtractionStatus
    extracted_at: datetime
    
    # Extracted data organized by section
    applicant: Dict[str, Any] = Field(default_factory=dict)
    underwriting: Dict[str, Any] = Field(default_factory=dict)
    operations_breakdown: List[ExtractedOperationBreakdown] = Field(default_factory=list)
    drivers: List[ExtractedDriver] = Field(default_factory=list)
    locations: List[Dict[str, Any]] = Field(default_factory=list)
    insurance_history: Dict[str, Any] = Field(default_factory=dict)
    risk_factors: Dict[str, Any] = Field(default_factory=dict)
    sales_operations: Dict[str, Any] = Field(default_factory=dict)
    service_operations: Dict[str, Any] = Field(default_factory=dict)
    coverage: Dict[str, Any] = Field(default_factory=dict)
    
    # Metadata
    raw_text: Optional[str] = Field(None, description="Raw extracted text")
    confidence_scores: Dict[str, float] = Field(
        default_factory=dict,
        description="Per-section confidence scores",
    )
    warnings: List[str] = Field(
        default_factory=list,
        description="Extraction warnings",
    )
    form_fields_debug: Optional[Dict[str, Any]] = Field(
        None,
        description="Raw form fields found in PDF (for debugging)",
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "job_id": "abc123",
                "status": "COMPLETED",
                "extracted_at": "2026-01-29T10:30:00Z",
                "applicant": {
                    "business_trade_name": "ABC Motors LLC",
                    "state": "TX",
                    "years_in_operation": 5,
                },
                "drivers": [
                    {
                        "name": "John Smith",
                        "license_state": "TX",
                        "has_cdl": False,
                        "confidence": 0.95,
                    }
                ],
                "confidence_scores": {
                    "applicant": 0.92,
                    "drivers": 0.88,
                },
            }
        }
