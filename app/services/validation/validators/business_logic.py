"""
Business Logic Validator - Layer 4

Validates insurance-specific business rules:
- Hobbyist detection (<15 cars)
- Dealer plate ratio (1:3 max)
- CDL requirements for commercial vehicles
- Coverage consistency
- Supplemental form requirements
"""

from decimal import Decimal
from typing import List, Tuple

from app.schemas.application import GarageApplicationSchema
from app.schemas.validation import ValidationErrorSchema
from app.schemas.common import ErrorSeverity
from app.services.validation.validators.base import BaseValidator


class BusinessLogicValidator(BaseValidator):
    """
    Layer 4: Business Logic Validation
    
    Validates insurance domain-specific rules that require understanding
    of garage operations and underwriting requirements.
    """
    
    # Operations that require supplemental questionnaires when >= 10%
    SUPPLEMENTAL_TRIGGERS: List[Tuple[str, int, str, str]] = [
        ("antique_classic", 10, "antique_classic_questionnaire", "Antique/Classic Auto Restoration Questionnaire"),
        ("boats", 10, "boat_watercraft_questionnaire", "Boat/Watercraft Questionnaire"),
        ("commercial_vehicles", 10, "heavy_vehicle_questionnaire", "Heavy Vehicle Questionnaire"),
        ("emergency_vehicles", 10, "emergency_vehicle_questionnaire", "Emergency Vehicle and Equipment Questionnaire"),
        ("golf_carts", 10, "golf_cart_questionnaire", "Golf Cart Questionnaire"),
        ("mobility_vehicles", 10, "mobility_vehicle_questionnaire", "Mobility Vehicle Questionnaire"),
        ("motorcycle", 10, "motorcycle_offroad_questionnaire", "Motorcycle & Off-Road Questionnaire"),
        ("rvs", 10, "rv_questionnaire", "Recreational Vehicle Questionnaire"),
        ("salvage", 10, "salvage_yard_questionnaire", "Salvage Yard Questionnaire"),
        ("storage", 10, "storage_facility_questionnaire", "Storage Facility Questionnaire"),
        ("towing", 10, "towing_operations_questionnaire", "Towing Operations Questionnaire"),
        ("valet", 10, "valet_parking_questionnaire", "Valet Parking Questionnaire"),
    ]
    
    async def validate(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Run all business logic validations"""
        errors: List[ValidationErrorSchema] = []
        
        # Hobbyist detection
        errors.extend(self._check_hobbyist(application))
        
        # Dealer plate ratio
        errors.extend(self._check_plate_ratio(application))
        
        # CDL requirements
        errors.extend(self._check_cdl_requirements(application))
        
        # Coverage consistency
        errors.extend(self._check_coverage_consistency(application))
        
        # Supplemental form requirements
        errors.extend(self._check_supplemental_requirements(application))
        
        # Wholesale questionnaire
        errors.extend(self._check_wholesale_questionnaire(application))
        
        # Auction questionnaire
        errors.extend(self._check_auction_questionnaire(application))
        
        # Key security practices
        errors.extend(self._check_key_security(application))
        
        return errors
    
    def _check_hobbyist(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Check for hobbyist classification (<15 cars annually)"""
        errors = []
        
        sales = application.sales_operations.annual_sales
        if sales is not None and sales > 0 and sales < 15:
            errors.append(self.create_error(
                rule_id="BL_HOBBYIST",
                severity=ErrorSeverity.WARNING,
                field_path="sales_operations.annual_sales",
                question_reference="Q32",
                page_number=6,
                error_message=(
                    f"Annual sales of {sales} vehicles may classify operation as 'hobbyist'"
                ),
                insurance_context=(
                    "Dealerships selling fewer than 15 cars annually are classified as "
                    "'hobbyists' with different underwriting requirements and coverage "
                    "options. This may affect available coverage and pricing."
                ),
                suggestion=(
                    "If this is a new dealership, estimate at least 15 annual sales "
                    "to avoid hobbyist classification."
                ),
                is_red_flag=False,
            ))
        
        return errors
    
    def _check_plate_ratio(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Check dealer plate to driver ratio (max 1:3)"""
        errors = []
        
        total_plates = (
            (application.sales_operations.auto_plates or 0) +
            (application.sales_operations.motorcycle_plates or 0)
        )
        driver_count = len(application.drivers)
        
        if total_plates > 0 and driver_count > 0:
            ratio = total_plates / driver_count
            
            if ratio > 3:
                errors.append(self.create_error(
                    rule_id="BL_PLATE_RATIO",
                    severity=ErrorSeverity.WARNING,
                    field_path="sales_operations.auto_plates",
                    question_reference="Q28",
                    page_number=5,
                    error_message=(
                        f"Dealer plate ratio is {ratio:.1f}:1 ({total_plates} plates "
                        f"for {driver_count} drivers). Maximum acceptable is 3:1."
                    ),
                    insurance_context=(
                        "A high plate-to-driver ratio suggests that people not listed on "
                        "the policy may be using dealer plates. This creates coverage gaps "
                        "because unlisted drivers are not covered, which can result in "
                        "denied claims."
                    ),
                    suggestion=(
                        "List all drivers who use dealer plates, or explain the plate usage. "
                        "Consider reducing the number of plates if some are unused."
                    ),
                    is_red_flag=True,
                ))
        
        return errors
    
    def _check_cdl_requirements(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Check CDL requirements for commercial vehicle operations"""
        errors = []
        
        # Find commercial vehicle operations
        for op in application.underwriting.operations_breakdown:
            if op.type in ["commercial_vehicles", "heavy_vehicles"]:
                total_pct = (op.repair_pct or Decimal(0)) + (op.sales_pct or Decimal(0))
                
                if total_pct >= Decimal(10):
                    # Check if any driver has CDL
                    has_cdl_driver = any(d.has_cdl for d in application.drivers)
                    
                    if not has_cdl_driver:
                        errors.append(self.create_error(
                            rule_id="BL_CDL_REQUIRED",
                            severity=ErrorSeverity.ERROR,
                            field_path="drivers",
                            question_reference="Q3",
                            page_number=2,
                            error_message=(
                                f"Commercial vehicle operations ({total_pct}%) require "
                                f"at least one CDL-licensed driver"
                            ),
                            insurance_context=(
                                "Commercial Driver's Licenses (CDL) are legally required "
                                "to operate heavy trucks, trailers, buses, and other "
                                "commercial vehicles. At least one listed driver must "
                                "have a valid CDL for commercial vehicle operations."
                            ),
                            suggestion=(
                                "Add a driver with a valid CDL, or mark an existing "
                                "driver's CDL status as 'Yes'."
                            ),
                        ))
                    break
        
        return errors
    
    def _check_coverage_consistency(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Check coverage selections are appropriate for operations"""
        errors = []
        
        # Service operations should have garagekeepers coverage
        if not application.service_operations.not_applicable:
            service_total = application.service_operations.service_total
            if service_total and service_total > Decimal(0):
                if not application.coverage.garagekeepers:
                    errors.append(self.create_error(
                        rule_id="BL_GARAGEKEEPERS_RECOMMENDED",
                        severity=ErrorSeverity.WARNING,
                        field_path="coverage.garagekeepers",
                        question_reference="Coverage",
                        page_number=7,
                        error_message=(
                            "Garagekeepers coverage recommended for service operations"
                        ),
                        insurance_context=(
                            "Garagekeepers coverage protects customer vehicles while in "
                            "your care, custody, or control for service or repair. "
                            "Without this coverage, damage to customer vehicles may not be covered."
                        ),
                        suggestion="Consider adding Garagekeepers coverage.",
                    ))
        
        # Dealer operations should have dealers physical damage
        if not application.sales_operations.not_applicable:
            if application.sales_operations.has_dealer_license:
                if not application.coverage.dealers_physical_damage:
                    errors.append(self.create_error(
                        rule_id="BL_DEALERS_PD_RECOMMENDED",
                        severity=ErrorSeverity.WARNING,
                        field_path="coverage.dealers_physical_damage",
                        question_reference="Coverage",
                        page_number=8,
                        error_message=(
                            "Dealers Physical Damage coverage recommended for dealer operations"
                        ),
                        insurance_context=(
                            "Dealers Physical Damage covers your inventory vehicles against "
                            "theft, damage, and other covered perils. This protects your "
                            "investment in inventory."
                        ),
                        suggestion="Consider adding Dealers Physical Damage coverage.",
                    ))
        
        # Liability coverage is required
        if not application.coverage.liability_per_accident:
            errors.append(self.create_error(
                rule_id="BL_LIABILITY_REQUIRED",
                severity=ErrorSeverity.CRITICAL,
                field_path="coverage.liability_per_accident",
                question_reference="Coverage",
                page_number=7,
                error_message="Liability coverage limit is required",
                insurance_context=(
                    "Garage Liability is the primary coverage for garage operations. "
                    "It covers liability arising from vehicle operations during business "
                    "activities (test drives, transporting from auctions, etc.)."
                ),
                suggestion="Specify the desired liability limit per accident.",
            ))
        
        return errors
    
    def _check_supplemental_requirements(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Check if supplemental questionnaires are required"""
        errors = []
        
        for op in application.underwriting.operations_breakdown:
            for op_type, threshold, form_id, form_name in self.SUPPLEMENTAL_TRIGGERS:
                if op.type == op_type:
                    total_pct = (op.repair_pct or Decimal(0)) + (op.sales_pct or Decimal(0))
                    
                    if total_pct >= Decimal(threshold):
                        errors.append(self.create_error(
                            rule_id=f"BL_SUPPLEMENTAL_{op_type.upper()}",
                            severity=ErrorSeverity.ERROR,
                            field_path="underwriting.operations_breakdown",
                            question_reference="Q2",
                            page_number=1,
                            error_message=(
                                f"{op_type.replace('_', ' ').title()} operations at {total_pct}% "
                                f"requires {form_name}"
                            ),
                            insurance_context=(
                                f"Operations of {threshold}% or more in {op_type.replace('_', ' ')} "
                                f"require additional underwriting information via a supplemental form."
                            ),
                            suggestion=f"Complete and attach the {form_name}.",
                            requires_supplemental=form_id,
                            actions={"attach_document": True},
                        ))
        
        return errors
    
    def _check_wholesale_questionnaire(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Check if wholesale questionnaire is required"""
        errors = []
        
        wholesale_pct = application.sales_operations.wholesale_pct
        if wholesale_pct and wholesale_pct > Decimal(0):
            errors.append(self.create_error(
                rule_id="BL_SUPPLEMENTAL_WHOLESALE",
                severity=ErrorSeverity.ERROR,
                field_path="sales_operations.wholesale_pct",
                question_reference="Q25",
                page_number=5,
                error_message=(
                    f"Wholesale operations ({wholesale_pct}%) require "
                    f"Wholesale Dealer Questionnaire"
                ),
                suggestion="Complete and attach the Wholesale Dealer Questionnaire.",
                requires_supplemental="wholesale_dealer_questionnaire",
                actions={"attach_document": True},
            ))
        
        return errors
    
    def _check_auction_questionnaire(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Check if auction questionnaire is required"""
        errors = []
        
        if application.sales_operations.operates_auction:
            errors.append(self.create_error(
                rule_id="BL_SUPPLEMENTAL_AUCTION",
                severity=ErrorSeverity.ERROR,
                field_path="sales_operations.operates_auction",
                question_reference="Q27",
                page_number=5,
                error_message="Auction operations require Auto Auction Questionnaire",
                suggestion="Complete and attach the Auto Auction Questionnaire.",
                requires_supplemental="auto_auction_questionnaire",
                actions={"attach_document": True},
            ))
        
        return errors
    
    def _check_key_security(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Check key security practices"""
        errors = []
        
        key_security = application.risk_factors.key_security
        if key_security:
            closed_methods = key_security.get('closed', [])
            
            # Warning if keys are left in vehicles when closed
            if 'in_on_vehicle' in [m.lower().replace(' ', '_') for m in closed_methods]:
                errors.append(self.create_error(
                    rule_id="BL_KEY_SECURITY_VEHICLE",
                    severity=ErrorSeverity.WARNING,
                    field_path="risk_factors.key_security",
                    question_reference="Q20",
                    page_number=4,
                    error_message=(
                        "Keys left in/on vehicles after hours increases theft risk"
                    ),
                    insurance_context=(
                        "Leaving keys in vehicles when the lot is closed significantly "
                        "increases the risk of theft. This may affect premium or eligibility."
                    ),
                    suggestion="Use a locked key cabinet in the office when closed.",
                ))
        
        return errors
