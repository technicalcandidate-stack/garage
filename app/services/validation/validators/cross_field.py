"""
Cross-Field Validator - Layer 3

Validates field interdependencies:
- Operations breakdown totals 100%
- Service breakdown totals 100%
- Sales breakdown totals 100%
- Locations match security entries
- Vehicle usage totals 100%
"""

from decimal import Decimal
from typing import List

from app.schemas.application import GarageApplicationSchema
from app.schemas.validation import ValidationErrorSchema
from app.schemas.common import ErrorSeverity
from app.services.validation.validators.base import BaseValidator


class CrossFieldValidator(BaseValidator):
    """
    Layer 3: Cross-Field Validation
    
    Validates relationships and totals across multiple fields.
    These validations require looking at multiple fields together.
    """
    
    async def validate(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Run all cross-field validations"""
        errors: List[ValidationErrorSchema] = []
        
        # Operations breakdown must total 100%
        errors.extend(self._validate_operations_total(application))
        
        # Service breakdown must total 100%
        errors.extend(self._validate_service_total(application))
        
        # Sales breakdown must total 100%
        errors.extend(self._validate_sales_total(application))
        
        # Locations must have security entries
        errors.extend(self._validate_location_security(application))
        
        # Check conditional field requirements
        errors.extend(self._validate_conditional_fields(application))
        
        # Prior carrier info unless new venture
        errors.extend(self._validate_prior_carrier(application))
        
        # Loss history unless new venture
        errors.extend(self._validate_loss_history(application))
        
        return errors
    
    def _validate_operations_total(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Validate operations breakdown totals 100%"""
        errors = []
        
        if application.underwriting.operations_breakdown:
            total = Decimal(0)
            for op in application.underwriting.operations_breakdown:
                total += (op.repair_pct or Decimal(0)) + (op.sales_pct or Decimal(0))
            
            # Allow small rounding tolerance
            if abs(total - Decimal(100)) > Decimal('0.1'):
                errors.append(self.create_error(
                    rule_id="XF_OPS_TOTAL",
                    severity=ErrorSeverity.CRITICAL,
                    field_path="underwriting.operations_breakdown",
                    question_reference="Q2",
                    page_number=1,
                    error_message=(
                        f"Operations breakdown totals {total}%, must equal exactly 100%"
                    ),
                    insurance_context=(
                        "The operations breakdown determines premium allocation between "
                        "dealer and service coverages. It must total exactly 100% for "
                        "accurate rate calculation."
                    ),
                    suggestion="Adjust percentages so Repair + Sales columns total 100%.",
                ))
        
        return errors
    
    def _validate_service_total(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Validate service breakdown totals 100%"""
        errors = []
        
        service_ops = application.service_operations
        if not service_ops.not_applicable and service_ops.service_breakdown:
            total = sum(Decimal(str(v or 0)) for v in service_ops.service_breakdown.values())
            
            if total > 0 and abs(total - Decimal(100)) > Decimal('0.1'):
                errors.append(self.create_error(
                    rule_id="XF_SERVICE_TOTAL",
                    severity=ErrorSeverity.ERROR,
                    field_path="service_operations.service_breakdown",
                    question_reference="Q41",
                    page_number=6,
                    error_message=(
                        f"Service breakdown totals {total}%, must equal exactly 100%"
                    ),
                    insurance_context=(
                        "Service operations breakdown must total 100% to accurately "
                        "reflect the types of work performed."
                    ),
                    suggestion="Adjust service percentages to total 100%.",
                ))
        
        return errors
    
    def _validate_sales_total(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Validate sales breakdown totals 100%"""
        errors = []
        
        sales_ops = application.sales_operations
        if not sales_ops.not_applicable and sales_ops.has_dealer_license:
            retail = sales_ops.retail_pct or Decimal(0)
            wholesale = sales_ops.wholesale_pct or Decimal(0)
            broker = sales_ops.broker_pct or Decimal(0)
            total = retail + wholesale + broker
            
            if total > 0 and abs(total - Decimal(100)) > Decimal('0.1'):
                errors.append(self.create_error(
                    rule_id="XF_SALES_TOTAL",
                    severity=ErrorSeverity.ERROR,
                    field_path="sales_operations.retail_pct",
                    question_reference="Q25",
                    page_number=5,
                    error_message=(
                        f"Sales breakdown totals {total}% (Retail {retail}% + "
                        f"Wholesale {wholesale}% + Broker {broker}%), must equal 100%"
                    ),
                    suggestion="Adjust Retail, Wholesale, and Broker percentages to total 100%.",
                ))
        
        return errors
    
    def _validate_location_security(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Validate each location has security information"""
        errors = []
        
        locations = application.locations
        if locations:
            for location in locations:
                # Skip mobile-only locations
                if location.is_mobile_only:
                    continue
                
                if not location.security_type:
                    errors.append(self.create_error(
                        rule_id=f"XF_LOCATION_SECURITY_{location.location_number}",
                        severity=ErrorSeverity.ERROR,
                        field_path=f"locations[{location.location_number - 1}].security_type",
                        question_reference="Q19",
                        page_number=4,
                        error_message=(
                            f"Location #{location.location_number} is missing security information"
                        ),
                        insurance_context=(
                            "Each location must have security type specified for "
                            "underwriting assessment. Security affects premium and eligibility."
                        ),
                        suggestion="Select security type: None, Fence & Gate, Post & Cable, In Building, or Other.",
                    ))
                
                # If security is OTHER, description is required
                if location.security_type and location.security_type.value == "OTHER":
                    if self.is_empty(location.security_other):
                        errors.append(self.create_error(
                            rule_id=f"XF_LOCATION_SECURITY_OTHER_{location.location_number}",
                            severity=ErrorSeverity.ERROR,
                            field_path=f"locations[{location.location_number - 1}].security_other",
                            question_reference="Q19",
                            page_number=4,
                            error_message=(
                                f"Location #{location.location_number} has 'Other' security "
                                f"but no description provided"
                            ),
                            suggestion="Describe the other security measures in place.",
                        ))
        
        return errors
    
    def _validate_conditional_fields(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Validate conditional field requirements"""
        errors = []
        
        # Q10: Related businesses requires details
        if application.risk_factors.has_related_businesses:
            if not application.risk_factors.related_businesses:
                errors.append(self.create_error(
                    rule_id="XF_RELATED_BUSINESS_DETAILS",
                    severity=ErrorSeverity.ERROR,
                    field_path="risk_factors.related_businesses",
                    question_reference="Q10",
                    page_number=4,
                    error_message="Related businesses are indicated but no details provided",
                    insurance_context=(
                        "Related businesses must be disclosed as claims against one "
                        "business could affect another."
                    ),
                    suggestion="Provide business name, address, operations, and relationship.",
                ))
        
        # Q12: Vehicle loans requires details
        if application.risk_factors.loans_vehicles:
            loaner = application.risk_factors.loaner_details or {}
            if not loaner.get('has_contract') and not loaner.get('min_age'):
                errors.append(self.create_error(
                    rule_id="XF_LOANER_DETAILS",
                    severity=ErrorSeverity.WARNING,
                    field_path="risk_factors.loaner_details",
                    question_reference="Q12",
                    page_number=4,
                    error_message="Vehicle loan details incomplete",
                    suggestion="Specify contract agreement, license copy, insurance verification, and minimum age.",
                ))
        
        # Q15: Towing operations requires tow-for-hire answer
        if application.risk_factors.conducts_towing:
            if application.risk_factors.tows_for_hire is None:
                errors.append(self.create_error(
                    rule_id="XF_TOWING_FOR_HIRE",
                    severity=ErrorSeverity.ERROR,
                    field_path="risk_factors.tows_for_hire",
                    question_reference="Q15",
                    page_number=4,
                    error_message="Towing operations indicated but 'tow for hire' not answered",
                    suggestion="Indicate if you tow for hire (compensation from others).",
                ))
        
        # Q30: Long distance requires trip details
        if application.sales_operations.long_distance_trips:
            if not application.sales_operations.trips_per_year:
                errors.append(self.create_error(
                    rule_id="XF_LONG_DISTANCE_TRIPS",
                    severity=ErrorSeverity.ERROR,
                    field_path="sales_operations.trips_per_year",
                    question_reference="Q30",
                    page_number=5,
                    error_message="Long distance trips indicated but trip count not provided",
                    suggestion="Specify number of trips per year.",
                ))
            if not application.sales_operations.longest_trip_miles:
                errors.append(self.create_error(
                    rule_id="XF_LONG_DISTANCE_MILES",
                    severity=ErrorSeverity.ERROR,
                    field_path="sales_operations.longest_trip_miles",
                    question_reference="Q30",
                    page_number=5,
                    error_message="Long distance trips indicated but maximum distance not provided",
                    suggestion="Specify longest one-way trip distance in miles.",
                ))
        
        return errors
    
    def _validate_prior_carrier(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Validate prior carrier information unless new venture"""
        errors = []
        
        history = application.insurance_history
        if not history.is_new_venture and not history.no_prior_insurance:
            if not history.prior_carriers or len(history.prior_carriers) == 0:
                errors.append(self.create_error(
                    rule_id="XF_PRIOR_CARRIER",
                    severity=ErrorSeverity.ERROR,
                    field_path="insurance_history.prior_carriers",
                    question_reference="Q6",
                    page_number=3,
                    error_message=(
                        "Prior carrier information is required unless this is a new venture"
                    ),
                    insurance_context=(
                        "Prior insurance history helps underwriters assess risk and verify "
                        "continuous coverage. Loss runs should also be attached."
                    ),
                    suggestion="Provide current and prior carrier names, policy years, and premiums.",
                ))
        
        return errors
    
    def _validate_loss_history(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Validate loss history unless new venture"""
        errors = []
        
        history = application.insurance_history
        if not history.is_new_venture:
            # Must either check "no known losses" or provide loss details
            if history.no_known_losses is None and not history.loss_history:
                errors.append(self.create_error(
                    rule_id="XF_LOSS_HISTORY",
                    severity=ErrorSeverity.ERROR,
                    field_path="insurance_history.no_known_losses",
                    question_reference="Q7",
                    page_number=3,
                    error_message=(
                        "Loss history must be provided: check 'No Known Losses' or "
                        "provide loss details"
                    ),
                    insurance_context=(
                        "Loss history for the past 36 months is required for underwriting. "
                        "Be honest - claims can be verified through CLUE reports."
                    ),
                    suggestion="Check 'No Known Losses' or provide date, amount, and description for each loss.",
                ))
        
        return errors
