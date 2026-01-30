"""
Pydantic schemas for garage application data.

These schemas handle:
- Data validation for API requests/responses
- Type coercion and formatting
- Documentation via OpenAPI
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Optional, List, Dict, Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import (
    BaseSchema,
    EntityType,
    AutoUseCode,
    SecurityType,
    TitleTransferTiming,
    ApplicationStatus,
)


# ============================================
# SUB-SCHEMAS
# ============================================

class OperationBreakdown(BaseSchema):
    """Single operation type breakdown"""
    type: str = Field(..., description="Operation type (e.g., 'private_passenger', 'boats')")
    repair_pct: Optional[Decimal] = Field(None, ge=0, le=100, description="Repair percentage")
    sales_pct: Optional[Decimal] = Field(None, ge=0, le=100, description="Sales percentage")


class ApplicantSchema(BaseSchema):
    """Applicant/business information section"""
    
    policy_period_from: Optional[date] = Field(None, description="Policy start date")
    policy_period_to: Optional[date] = Field(None, description="Policy end date")
    business_trade_name: Optional[str] = Field(None, max_length=255, description="Legal business name")
    business_entity_type: Optional[EntityType] = Field(None, description="Business structure")
    mailing_address: Optional[str] = Field(None, max_length=500)
    city: Optional[str] = Field(None, max_length=100)
    county: Optional[str] = Field(None, max_length=100)
    state: Optional[str] = Field(None, max_length=2, description="2-letter state code")
    zip_code: Optional[str] = Field(None, max_length=10)
    phone: Optional[str] = Field(None, max_length=20)
    website: Optional[str] = Field(None, max_length=255)
    inspection_contact: Optional[str] = Field(None, max_length=255)
    inspection_phone: Optional[str] = Field(None, max_length=20)
    years_in_operation: Optional[int] = Field(None, ge=0, description="Years business has operated")
    years_experience: Optional[int] = Field(None, ge=0, description="Years of industry experience")
    experience_explanation: Optional[str] = Field(None, description="Required if < 3 years in business")
    description_of_ops: Optional[str] = Field(None, description="Description of operations")
    
    @field_validator('zip_code')
    @classmethod
    def validate_zip(cls, v: Optional[str]) -> Optional[str]:
        if v:
            v = v.strip()
            # Accept 5-digit or 5+4 format
            if not (len(v) == 5 or (len(v) == 10 and v[5] == '-')):
                if v.isdigit() and len(v) == 9:
                    v = f"{v[:5]}-{v[5:]}"
        return v
    
    @field_validator('state')
    @classmethod
    def validate_state(cls, v: Optional[str]) -> Optional[str]:
        if v:
            v = v.upper().strip()
            if len(v) != 2:
                raise ValueError('State must be 2-letter code')
        return v


class DriverSchema(BaseSchema):
    """Driver/employee information"""
    
    id: Optional[str] = None
    location_number: Optional[int] = Field(None, description="Location number (1-4 expected)")
    name: Optional[str] = Field(None, description="Driver's full name")
    date_of_birth: Optional[date] = None
    driver_license_number: Optional[str] = Field(None, max_length=100)
    license_state: Optional[str] = Field(None, max_length=10)
    has_cdl: Optional[bool] = Field(None, description="Has Commercial Driver's License")
    auto_use_code: Optional[str] = Field(None, description="A=Personal, B=Business, C=Excluded")
    has_personal_auto_policy: Optional[bool] = Field(None, description="Has personal auto insurance")
    violations_accidents: Optional[str] = Field(None, description="Past 3 years violations/accidents")
    employment_type: Optional[str] = Field(None, description="FULL_TIME or PART_TIME")
    status_code: Optional[int] = Field(None, description="Employee status code (1-10)")
    confidence: Optional[float] = Field(None, description="Extraction confidence score")
    
    @field_validator('license_state')
    @classmethod
    def validate_license_state(cls, v: Optional[str]) -> Optional[str]:
        if v:
            v = v.upper().strip()[:2]  # Take first 2 chars only
        return v
    
    @field_validator('auto_use_code')
    @classmethod
    def validate_auto_use_code(cls, v: Optional[str]) -> Optional[str]:
        if v:
            v = v.upper().strip()
            if v not in ('A', 'B', 'C'):
                return None  # Invalid code, set to None
        return v


class LocationSchema(BaseSchema):
    """Garage operation location"""
    
    location_number: Optional[int] = Field(None, description="Location number (1-4 expected)")
    address: Optional[str] = Field(None, max_length=500)
    zip_code: Optional[str] = Field(None, max_length=20)
    is_mobile_only: Optional[bool] = Field(False, description="True if 100% mobile operations")
    security_type: Optional[str] = Field(None, description="Lot security type")
    security_other: Optional[str] = Field(None, max_length=255, description="Description if OTHER")


class InsuranceHistorySchema(BaseSchema):
    """Prior insurance information"""
    
    is_new_venture: bool = Field(False, description="New business with no prior operations")
    no_prior_insurance: bool = Field(False, description="Existing business without prior insurance")
    prior_carriers: List[Dict[str, Any]] = Field(default_factory=list)
    no_known_losses: Optional[bool] = None
    loss_history: List[Dict[str, Any]] = Field(default_factory=list)
    has_been_cancelled: Optional[bool] = Field(None, description="Prior cancellation/declination")
    cancellation_explanation: Optional[str] = None


class RiskFactorsSchema(BaseSchema):
    """Risk factor questions"""
    
    has_related_businesses: Optional[bool] = None
    related_businesses: List[Dict[str, Any]] = Field(default_factory=list)
    rents_space: Optional[bool] = None
    rental_details: Optional[Dict[str, Any]] = None
    loans_vehicles: Optional[bool] = None
    loaner_details: Optional[Dict[str, Any]] = None
    firearms_on_premises: Optional[bool] = None
    dogs_on_premises: Optional[bool] = None
    dogs_secured: Optional[bool] = None
    conducts_towing: Optional[bool] = None
    tows_for_hire: Optional[bool] = None
    transporter_plates_count: Optional[int] = Field(None, ge=0)
    transporter_plate_usage: Optional[str] = None
    transporter_plate_numbers: Optional[str] = None
    leases_plates: Optional[bool] = Field(None, description="RED FLAG if True")
    leases_vehicles: Optional[bool] = None
    rental_coverage_elsewhere: Optional[bool] = None
    parks_on_street: Optional[bool] = Field(None, description="WARNING if True")
    stores_offsite: Optional[bool] = None
    offsite_details: Optional[str] = None
    racing_exposure: Optional[Dict[str, Any]] = None
    key_security: Optional[Dict[str, List[str]]] = None


class SalesOperationsSchema(BaseSchema):
    """Sales/dealer operations"""
    
    not_applicable: bool = Field(False, description="Check if no dealer operations")
    has_dealer_license: Optional[bool] = None
    license_states: List[str] = Field(default_factory=list)
    retail_pct: Optional[Decimal] = Field(None, ge=0, le=100)
    wholesale_pct: Optional[Decimal] = Field(None, ge=0, le=100)
    broker_pct: Optional[Decimal] = Field(None, ge=0, le=100)
    imports_exports: Optional[bool] = None
    operates_auction: Optional[bool] = None
    pawn_operations: Optional[Dict[str, Any]] = None
    auto_plates: Optional[int] = Field(None, ge=0, description="Number of auto dealer plates")
    motorcycle_plates: Optional[int] = Field(None, ge=0)
    boat_plates: Optional[int] = Field(None, ge=0)
    trailer_plates: Optional[int] = Field(None, ge=0)
    transport_method: Optional[Dict[str, Any]] = None
    long_distance_trips: Optional[bool] = None
    trips_per_year: Optional[int] = Field(None, ge=0)
    longest_trip_miles: Optional[int] = Field(None, ge=0)
    delivery_operations: Optional[Dict[str, Any]] = None
    annual_sales: Optional[int] = Field(None, ge=0, description="<15 triggers hobbyist warning")
    sight_unseen_pct: Optional[Decimal] = Field(None, ge=0, le=100)
    consignment_sales: Optional[int] = Field(None, ge=0)
    sells_salvage: Optional[bool] = None
    repairs_salvage: Optional[bool] = None
    salvage_repair_breakdown: Optional[Dict[str, Any]] = None
    title_transfer_timing: Optional[TitleTransferTiming] = None
    buy_here_pay_here: Optional[bool] = None
    self_repossession: Optional[bool] = None
    rides_along_test_drives: Optional[bool] = None
    verifies_license: Optional[bool] = Field(None, description="WARNING if False")
    allows_extended_test_drives: Optional[bool] = Field(None, description="RED FLAG if True")
    rideshare_use: Optional[bool] = None
    
    @property
    def total_plates(self) -> int:
        """Total dealer plates (autos + motorcycles)"""
        return (self.auto_plates or 0) + (self.motorcycle_plates or 0)
    
    @property
    def sales_breakdown_total(self) -> Decimal:
        """Sum of sales breakdown percentages"""
        return (self.retail_pct or 0) + (self.wholesale_pct or 0) + (self.broker_pct or 0)


class ServiceOperationsSchema(BaseSchema):
    """Service/repair operations"""
    
    not_applicable: bool = Field(False, description="Check if no service operations")
    service_breakdown: Dict[str, Decimal] = Field(default_factory=dict, description="Service type percentages")
    subcontracts_work: Optional[bool] = None
    obtains_coi: Optional[bool] = Field(None, description="Obtains certificates of insurance")
    subcontract_details: Optional[str] = None
    signs_posted: Optional[bool] = Field(None, description="Signs to keep customers out of work area")
    sells_gasoline: Optional[bool] = None
    gasoline_details: Optional[Dict[str, Any]] = None
    sells_lpg: Optional[bool] = None
    lpg_details: Optional[Dict[str, Any]] = None
    adas_details: Optional[Dict[str, Any]] = None
    lift_kit_details: Optional[Dict[str, Any]] = None
    paint_details: Optional[Dict[str, Any]] = None
    flammable_storage: Optional[bool] = None
    performance_details: Optional[Dict[str, Any]] = None
    charging_stations: Optional[bool] = None
    customer_pickup: Optional[Dict[str, Any]] = None
    tire_operations: Optional[Dict[str, Any]] = None
    
    @property
    def service_total(self) -> Decimal:
        """Sum of service breakdown percentages"""
        return sum(Decimal(str(v)) for v in self.service_breakdown.values())


class CoverageSchema(BaseSchema):
    """Coverage requested"""
    
    liability_per_accident: Optional[Decimal] = Field(None, description="Liability limit per accident")
    liability_aggregate: Optional[Decimal] = Field(None, description="Aggregate liability limit")
    liability_deductible: Optional[Decimal] = None
    broadened_coverage: Optional[bool] = None
    errors_omissions_limit: Optional[Decimal] = None
    medical_payments_limit: Optional[Decimal] = None
    medical_payments_type: Optional[str] = None
    uninsured_motorist: Optional[Decimal] = None
    underinsured_motorist: Optional[Decimal] = None
    garagekeepers: Optional[Dict[str, Any]] = Field(None, description="Per-location details")
    garagekeepers_deductible: Optional[Decimal] = None
    dealers_physical_damage: Optional[Dict[str, Any]] = Field(None, description="Per-location details")
    dealers_pd_deductible: Optional[Decimal] = None
    optional_coverages: List[str] = Field(default_factory=list)
    scheduled_autos: List[Dict[str, Any]] = Field(default_factory=list)


class UnderwritingSchema(BaseSchema):
    """General underwriting information"""
    
    gross_receipts_sales: Optional[Decimal] = Field(None, ge=0)
    gross_receipts_service: Optional[Decimal] = Field(None, ge=0)
    operations_breakdown: List[OperationBreakdown] = Field(default_factory=list)
    
    @property
    def operations_total(self) -> Decimal:
        """Calculate total of all operations percentages"""
        total = Decimal(0)
        for op in self.operations_breakdown:
            total += (op.repair_pct or 0) + (op.sales_pct or 0)
        return total


# ============================================
# MAIN APPLICATION SCHEMAS
# ============================================

class GarageApplicationSchema(BaseSchema):
    """Complete garage application data"""
    
    id: Optional[UUID] = None
    status: Optional[ApplicationStatus] = ApplicationStatus.DRAFT
    
    applicant: ApplicantSchema = Field(default_factory=ApplicantSchema)
    underwriting: UnderwritingSchema = Field(default_factory=UnderwritingSchema)
    drivers: List[DriverSchema] = Field(default_factory=list)
    locations: List[LocationSchema] = Field(default_factory=list)
    insurance_history: InsuranceHistorySchema = Field(default_factory=InsuranceHistorySchema)
    risk_factors: RiskFactorsSchema = Field(default_factory=RiskFactorsSchema)
    sales_operations: SalesOperationsSchema = Field(default_factory=SalesOperationsSchema)
    service_operations: ServiceOperationsSchema = Field(default_factory=ServiceOperationsSchema)
    coverage: CoverageSchema = Field(default_factory=CoverageSchema)
    
    # Metadata
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    original_pdf_url: Optional[str] = None


class GarageApplicationCreate(BaseModel):
    """Schema for creating a new application"""
    
    source: str = Field(..., description="Source: 'pdf_upload', 'manual_entry', or 'api'")
    pdf_url: Optional[str] = Field(None, description="URL of uploaded PDF")
    data: Optional[GarageApplicationSchema] = Field(None, description="Application data for manual entry")


class GarageApplicationUpdate(BaseModel):
    """Schema for updating an application"""
    
    applicant: Optional[ApplicantSchema] = None
    underwriting: Optional[UnderwritingSchema] = None
    drivers: Optional[List[DriverSchema]] = None
    locations: Optional[List[LocationSchema]] = None
    insurance_history: Optional[InsuranceHistorySchema] = None
    risk_factors: Optional[RiskFactorsSchema] = None
    sales_operations: Optional[SalesOperationsSchema] = None
    service_operations: Optional[ServiceOperationsSchema] = None
    coverage: Optional[CoverageSchema] = None


class GarageApplicationResponse(GarageApplicationSchema):
    """Response schema for application endpoints"""
    
    id: UUID
    status: ApplicationStatus
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True
