"""
Red Flag Validator - Layer 5

Detects critical underwriting concerns that require immediate attention:
- Plate loaning (CRITICAL)
- Extended test drives (CRITICAL)
- Street parking (WARNING)
- No license verification (WARNING)
- Out-of-state drivers (detected in semantic, flagged here)
"""

from typing import List

from app.schemas.application import GarageApplicationSchema
from app.schemas.validation import ValidationErrorSchema
from app.schemas.common import ErrorSeverity
from app.services.validation.validators.base import BaseValidator


class RedFlagValidator(BaseValidator):
    """
    Layer 5: Red Flag Detection
    
    Identifies critical underwriting concerns that may affect insurability.
    These issues require immediate attention and often underwriter review.
    """
    
    async def validate(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Run all red flag detection"""
        errors: List[ValidationErrorSchema] = []
        
        # CRITICAL: Plate loaning
        errors.extend(self._check_plate_loaning(application))
        
        # CRITICAL: Extended test drives
        errors.extend(self._check_extended_test_drives(application))
        
        # WARNING: Street parking
        errors.extend(self._check_street_parking(application))
        
        # WARNING: No license verification
        errors.extend(self._check_license_verification(application))
        
        # WARNING: No ride along on test drives
        errors.extend(self._check_test_drive_practices(application))
        
        # WARNING: Dogs on premises not secured
        errors.extend(self._check_dogs_secured(application))
        
        # WARNING: Rideshare use
        errors.extend(self._check_rideshare_use(application))
        
        # INFO: Buy here pay here (not encouraged)
        errors.extend(self._check_buy_here_pay_here(application))
        
        # WARNING: Title transfer timing
        errors.extend(self._check_title_transfer_timing(application))
        
        return errors
    
    def _check_plate_loaning(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """CRITICAL: Check if applicant loans dealer plates"""
        errors = []
        
        if application.risk_factors.leases_plates is True:
            errors.append(self.create_error(
                rule_id="RF_PLATE_LOANING",
                severity=ErrorSeverity.CRITICAL,
                field_path="risk_factors.leases_plates",
                question_reference="Q17",
                page_number=4,
                error_message=(
                    "CRITICAL: Applicant loans, rents, or leases dealer plates to others"
                ),
                insurance_context=(
                    "Loaning, renting, or leasing dealer plates to non-employees is a "
                    "serious violation that typically makes the applicant UNINSURABLE. "
                    "Dealer plates must only be used by listed drivers for legitimate "
                    "business purposes. This practice creates massive liability exposure "
                    "as unlisted/unknown individuals would be operating vehicles."
                ),
                suggestion=(
                    "This practice MUST stop immediately. If this is currently occurring, "
                    "the application will likely be declined. Consult with underwriting."
                ),
                is_red_flag=True,
                actions={
                    "go_to_field": True,
                    "escalate": True,
                    "acknowledge": False,
                },
            ))
        
        return errors
    
    def _check_extended_test_drives(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """CRITICAL: Check if applicant allows extended test drives"""
        errors = []
        
        if application.sales_operations.allows_extended_test_drives is True:
            errors.append(self.create_error(
                rule_id="RF_EXTENDED_TEST_DRIVES",
                severity=ErrorSeverity.CRITICAL,
                field_path="sales_operations.allows_extended_test_drives",
                question_reference="Q39",
                page_number=6,
                error_message=(
                    "CRITICAL: Applicant allows overnight or extended test drives"
                ),
                insurance_context=(
                    "Extended test drives (overnight or multi-day) create SIGNIFICANT "
                    "underwriting concerns:\n"
                    "- Loss of custody and control of vehicle\n"
                    "- Potential for theft or unauthorized use\n"
                    "- Liability for accidents during extended period\n"
                    "- Difficulty verifying who is actually driving\n\n"
                    "This practice is strongly discouraged and may result in declination "
                    "or significant premium increase."
                ),
                suggestion=(
                    "Extended test drives should be PROHIBITED. Standard test drives "
                    "should be limited to 30-60 minutes with dealer ride-along. "
                    "Requires underwriter review."
                ),
                is_red_flag=True,
                actions={
                    "go_to_field": True,
                    "escalate": True,
                    "acknowledge": False,
                },
            ))
        
        return errors
    
    def _check_street_parking(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """WARNING: Check if vehicles are parked on street"""
        errors = []
        
        if application.risk_factors.parks_on_street is True:
            errors.append(self.create_error(
                rule_id="RF_STREET_PARKING",
                severity=ErrorSeverity.WARNING,
                field_path="risk_factors.parks_on_street",
                question_reference="Q21",
                page_number=5,
                error_message=(
                    "Applicant parks customer vehicles on the street"
                ),
                insurance_context=(
                    "Parking customer vehicles on public streets significantly increases "
                    "risk of:\n"
                    "- Theft (much easier to steal from street vs. secured lot)\n"
                    "- Vandalism and malicious mischief\n"
                    "- Collision damage from passing traffic\n"
                    "- Weather damage\n\n"
                    "This may result in higher premiums, higher deductibles, or "
                    "coverage limitations."
                ),
                suggestion=(
                    "Keep ALL vehicles (owned and customer) on secured business premises. "
                    "If space is limited, consider offsite secured storage."
                ),
                is_red_flag=True,
            ))
        
        return errors
    
    def _check_license_verification(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """WARNING: Check if licenses are verified before test drives"""
        errors = []
        
        if application.sales_operations.verifies_license is False:
            errors.append(self.create_error(
                rule_id="RF_NO_LICENSE_VERIFICATION",
                severity=ErrorSeverity.WARNING,
                field_path="sales_operations.verifies_license",
                question_reference="Q38",
                page_number=6,
                error_message=(
                    "Applicant does NOT verify driver's license before test drives"
                ),
                insurance_context=(
                    "Verifying that a customer has a valid driver's license IN HAND "
                    "before allowing test drives is a critical risk management practice. "
                    "Without verification:\n"
                    "- Unlicensed drivers may operate vehicles\n"
                    "- Suspended/revoked license holders may drive\n"
                    "- Claims may be complicated or denied\n\n"
                    "This is considered a best practice by all carriers."
                ),
                suggestion=(
                    "Implement a license verification policy: Always check that the "
                    "customer has a valid, current driver's license before any test drive."
                ),
                is_red_flag=True,
            ))
        
        return errors
    
    def _check_test_drive_practices(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """WARNING: Check test drive ride-along practice"""
        errors = []
        
        if application.sales_operations.rides_along_test_drives is False:
            errors.append(self.create_error(
                rule_id="RF_NO_RIDE_ALONG",
                severity=ErrorSeverity.WARNING,
                field_path="sales_operations.rides_along_test_drives",
                question_reference="Q37",
                page_number=6,
                error_message=(
                    "Applicant does NOT ride along on test drives"
                ),
                insurance_context=(
                    "Riding along during test drives provides:\n"
                    "- Oversight of how the vehicle is being driven\n"
                    "- Ability to intervene if necessary\n"
                    "- Protection against theft (customer driving away)\n"
                    "- Opportunity to demonstrate vehicle features\n\n"
                    "While not always required, this is a strong risk management practice."
                ),
                suggestion=(
                    "Consider implementing a ride-along policy for all test drives, "
                    "especially for higher-value vehicles."
                ),
                is_red_flag=False,  # Not as critical as extended test drives
            ))
        
        return errors
    
    def _check_dogs_secured(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """WARNING: Check if dogs on premises are secured"""
        errors = []
        
        if application.risk_factors.dogs_on_premises is True:
            if application.risk_factors.dogs_secured is False:
                errors.append(self.create_error(
                    rule_id="RF_DOGS_NOT_SECURED",
                    severity=ErrorSeverity.WARNING,
                    field_path="risk_factors.dogs_secured",
                    question_reference="Q14",
                    page_number=4,
                    error_message=(
                        "Dogs on premises are NOT kept in a pen away from customers"
                    ),
                    insurance_context=(
                        "Dog bites are a significant liability exposure. Dogs on business "
                        "premises should be kept in a secure pen/area away from customers "
                        "and their vehicles during business hours."
                    ),
                    suggestion=(
                        "Secure dogs in a pen or separate area away from customer areas "
                        "during business hours."
                    ),
                    is_red_flag=True,
                ))
        
        return errors
    
    def _check_rideshare_use(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """WARNING: Check if owned vehicles are used for rideshare"""
        errors = []
        
        if application.sales_operations.rideshare_use is True:
            errors.append(self.create_error(
                rule_id="RF_RIDESHARE_USE",
                severity=ErrorSeverity.WARNING,
                field_path="sales_operations.rideshare_use",
                question_reference="Q40",
                page_number=6,
                error_message=(
                    "Owned autos are used for rideshare programs (Uber, Lyft, etc.)"
                ),
                insurance_context=(
                    "Using business vehicles for rideshare creates significant exposure:\n"
                    "- Commercial livery exposure not typically covered\n"
                    "- Gap between personal, TNC, and commercial coverage\n"
                    "- Increased wear and high-mileage use\n\n"
                    "This may require separate rideshare coverage."
                ),
                suggestion=(
                    "Consider separate rideshare/TNC insurance. Discuss with "
                    "underwriting how this affects the garage policy."
                ),
                is_red_flag=True,
            ))
        
        return errors
    
    def _check_buy_here_pay_here(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """INFO: Note if buy-here-pay-here is offered"""
        errors = []
        
        if application.sales_operations.buy_here_pay_here is True:
            errors.append(self.create_error(
                rule_id="RF_BUY_HERE_PAY_HERE",
                severity=ErrorSeverity.INFO,
                field_path="sales_operations.buy_here_pay_here",
                question_reference="Q35",
                page_number=6,
                error_message=(
                    "Applicant offers Buy Here / Pay Here financing"
                ),
                insurance_context=(
                    "Buy Here Pay Here (BHPH) operations have different risk profiles:\n"
                    "- Higher credit risk customers\n"
                    "- Potential for repossession\n"
                    "- Additional administrative/legal exposure\n\n"
                    "This may affect premium. If not already doing BHPH, it's "
                    "generally not recommended to start."
                ),
                suggestion=(
                    "If not currently offering BHPH, consider whether it's worth "
                    "the additional cost and complexity."
                ),
                is_red_flag=False,
            ))
        
        return errors
    
    def _check_title_transfer_timing(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """WARNING: Check title transfer timing"""
        errors = []
        
        timing = application.sales_operations.title_transfer_timing
        if timing and timing.value == "OTHER":
            errors.append(self.create_error(
                rule_id="RF_TITLE_TRANSFER_DELAYED",
                severity=ErrorSeverity.WARNING,
                field_path="sales_operations.title_transfer_timing",
                question_reference="Q34",
                page_number=6,
                error_message=(
                    "Title and registration paperwork is not transferred daily"
                ),
                insurance_context=(
                    "Best practice is to take title and registration paperwork to "
                    "the county clerk's office DAILY (day of sale). Delays can create:\n"
                    "- Title issues and customer complaints\n"
                    "- Regulatory compliance problems\n"
                    "- Liability exposure if sold vehicle is in accident\n"
                ),
                suggestion=(
                    "Process title transfers daily to ensure proper documentation "
                    "and reduce liability exposure."
                ),
                is_red_flag=False,
            ))
        
        return errors
