"""
SQLAlchemy models for garage applications.

These models store the parsed and validated application data.
"""

import enum
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    Column, String, Integer, Boolean, Date, Numeric,
    Text, ForeignKey, Enum, JSON
)
from sqlalchemy.orm import relationship

from app.models.base import Base, GUID


class ApplicationStatus(str, enum.Enum):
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


class EntityType(str, enum.Enum):
    """Business entity types"""
    INDIVIDUAL = "INDIVIDUAL"
    PARTNERSHIP = "PARTNERSHIP"
    CORPORATION = "CORPORATION"
    LLC = "LLC"
    OTHER = "OTHER"


class AutoUseCode(str, enum.Enum):
    """Driver auto use classification"""
    A = "A"  # Personal use
    B = "B"  # Business only
    C = "C"  # Excluded


class SecurityType(str, enum.Enum):
    """Lot security types"""
    NONE = "NONE"
    FENCE_AND_GATE = "FENCE_AND_GATE"
    POST_AND_CABLE = "POST_AND_CABLE"
    IN_BUILDING = "IN_BUILDING"
    OTHER = "OTHER"


class Application(Base):
    """
    Main garage application model.
    
    Stores all application data in a combination of normalized columns
    and JSON fields for complex/variable data.
    """
    
    __tablename__ = "applications"
    
    # Status
    status = Column(
        Enum(ApplicationStatus),
        default=ApplicationStatus.DRAFT,
        nullable=False,
    )
    
    # PDF Storage
    original_pdf_url = Column(String(500))
    extracted_at = Column(Date)
    
    # Applicant Information
    policy_period_from = Column(Date)
    policy_period_to = Column(Date)
    business_trade_name = Column(String(255))
    business_entity_type = Column(Enum(EntityType))
    mailing_address = Column(String(500))
    city = Column(String(100))
    county = Column(String(100))
    state = Column(String(2))
    zip_code = Column(String(10))
    phone = Column(String(20))
    website = Column(String(255))
    inspection_contact = Column(String(255))
    inspection_phone = Column(String(20))
    years_in_operation = Column(Integer)
    years_experience = Column(Integer)
    experience_explanation = Column(Text)
    description_of_ops = Column(Text)
    
    # Underwriting Information (JSON for flexibility)
    gross_receipts_sales = Column(Numeric(12, 2))
    gross_receipts_service = Column(Numeric(12, 2))
    operations_breakdown = Column(JSON, default=list)  # Array of {type, repair_pct, sales_pct}
    
    # Insurance History
    is_new_venture = Column(Boolean, default=False)
    no_prior_insurance = Column(Boolean, default=False)
    prior_carriers = Column(JSON, default=list)  # Array of carrier info
    no_known_losses = Column(Boolean)
    loss_history = Column(JSON, default=list)  # Array of loss records
    has_been_cancelled = Column(Boolean)
    cancellation_explanation = Column(Text)
    
    # Risk Factors
    has_related_businesses = Column(Boolean)
    related_businesses = Column(JSON, default=list)
    rents_space = Column(Boolean)
    rental_details = Column(JSON)
    loans_vehicles = Column(Boolean)
    loaner_details = Column(JSON)
    firearms_on_premises = Column(Boolean)
    dogs_on_premises = Column(Boolean)
    dogs_secured = Column(Boolean)
    conducts_towing = Column(Boolean)
    tows_for_hire = Column(Boolean)
    transporter_plates_count = Column(Integer)
    transporter_plate_usage = Column(Text)
    transporter_plate_numbers = Column(Text)
    leases_plates = Column(Boolean)  # RED FLAG if True
    leases_vehicles = Column(Boolean)
    rental_coverage_elsewhere = Column(Boolean)
    parks_on_street = Column(Boolean)  # WARNING if True
    stores_offsite = Column(Boolean)
    offsite_details = Column(Text)
    racing_exposure = Column(JSON)
    key_security = Column(JSON)  # {business_hours: [], closed: []}
    
    # Sales Operations
    sales_not_applicable = Column(Boolean, default=False)
    has_dealer_license = Column(Boolean)
    license_states = Column(JSON, default=list)  # List of state codes
    retail_pct = Column(Numeric(5, 2))
    wholesale_pct = Column(Numeric(5, 2))
    broker_pct = Column(Numeric(5, 2))
    imports_exports = Column(Boolean)
    operates_auction = Column(Boolean)
    pawn_operations = Column(JSON)
    auto_plates = Column(Integer)
    motorcycle_plates = Column(Integer)
    boat_plates = Column(Integer)
    trailer_plates = Column(Integer)
    transport_method = Column(JSON)
    long_distance_trips = Column(Boolean)
    trips_per_year = Column(Integer)
    longest_trip_miles = Column(Integer)
    delivery_operations = Column(JSON)
    annual_sales = Column(Integer)  # <15 = Hobbyist warning
    sight_unseen_pct = Column(Numeric(5, 2))
    consignment_sales = Column(Integer)
    sells_salvage = Column(Boolean)
    repairs_salvage = Column(Boolean)
    salvage_repair_breakdown = Column(JSON)
    title_transfer_timing = Column(String(20))  # DAILY, WEEKLY, OTHER
    buy_here_pay_here = Column(Boolean)
    self_repossession = Column(Boolean)
    rides_along_test_drives = Column(Boolean)
    verifies_license = Column(Boolean)  # WARNING if False
    allows_extended_test_drives = Column(Boolean)  # RED FLAG if True
    rideshare_use = Column(Boolean)
    
    # Service Operations
    service_not_applicable = Column(Boolean, default=False)
    service_breakdown = Column(JSON, default=dict)  # {service_type: pct}
    subcontracts_work = Column(Boolean)
    obtains_coi = Column(Boolean)
    subcontract_details = Column(Text)
    signs_posted = Column(Boolean)
    sells_gasoline = Column(Boolean)
    gasoline_details = Column(JSON)
    sells_lpg = Column(Boolean)
    lpg_details = Column(JSON)
    adas_details = Column(JSON)
    lift_kit_details = Column(JSON)
    paint_details = Column(JSON)
    flammable_storage = Column(Boolean)
    performance_details = Column(JSON)
    charging_stations = Column(Boolean)
    customer_pickup = Column(JSON)
    tire_operations = Column(JSON)
    
    # Coverage Requested
    liability_per_accident = Column(Numeric(12, 2))
    liability_aggregate = Column(Numeric(12, 2))
    liability_deductible = Column(Numeric(10, 2))
    broadened_coverage = Column(Boolean)
    errors_omissions_limit = Column(Numeric(10, 2))
    medical_payments_limit = Column(Numeric(10, 2))
    medical_payments_type = Column(String(20))  # PREMISES_ONLY, PREMISES_AND_AUTO
    uninsured_motorist = Column(Numeric(10, 2))
    underinsured_motorist = Column(Numeric(10, 2))
    garagekeepers = Column(JSON)  # Per-location details
    garagekeepers_deductible = Column(Numeric(10, 2))
    dealers_physical_damage = Column(JSON)  # Per-location details
    dealers_pd_deductible = Column(Numeric(10, 2))
    optional_coverages = Column(JSON, default=list)
    scheduled_autos = Column(JSON, default=list)
    
    # Relationships
    drivers = relationship("Driver", back_populates="application", cascade="all, delete-orphan")
    locations = relationship("Location", back_populates="application", cascade="all, delete-orphan")
    validation_results = relationship("ValidationResult", back_populates="application", cascade="all, delete-orphan")
    
    # Agent/Metadata
    agent_id = Column(GUID())
    
    def __repr__(self) -> str:
        return f"<Application(id={self.id}, business={self.business_trade_name}, status={self.status})>"


class Driver(Base):
    """
    Driver/employee information.
    
    All persons who may drive vehicles must be listed.
    """
    
    __tablename__ = "drivers"
    
    application_id = Column(
        GUID(),
        ForeignKey("applications.id", ondelete="CASCADE"),
        nullable=False,
    )
    
    location_number = Column(Integer)
    name = Column(String(255), nullable=False)
    date_of_birth = Column(Date)
    driver_license_number = Column(String(50))
    license_state = Column(String(2))
    has_cdl = Column(Boolean)
    auto_use_code = Column(Enum(AutoUseCode))
    has_personal_auto_policy = Column(Boolean)
    violations_accidents = Column(Text)
    employment_type = Column(String(20))  # FULL_TIME, PART_TIME
    status_code = Column(Integer)  # 1-10 per form legend
    
    # Relationship
    application = relationship("Application", back_populates="drivers")
    
    def __repr__(self) -> str:
        return f"<Driver(id={self.id}, name={self.name})>"


class Location(Base):
    """
    Garage operation locations.
    
    Each location needs security information and may have separate coverage limits.
    """
    
    __tablename__ = "locations"
    
    application_id = Column(
        GUID(),
        ForeignKey("applications.id", ondelete="CASCADE"),
        nullable=False,
    )
    
    location_number = Column(Integer, nullable=False)
    address = Column(String(500))
    zip_code = Column(String(10))
    is_mobile_only = Column(Boolean, default=False)
    security_type = Column(Enum(SecurityType))
    security_other = Column(String(255))
    
    # Relationship
    application = relationship("Application", back_populates="locations")
    
    def __repr__(self) -> str:
        return f"<Location(id={self.id}, number={self.location_number})>"
