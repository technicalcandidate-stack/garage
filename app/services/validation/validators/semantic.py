"""
Semantic Validator - Layer 2

Validates business meaning and conventions:
- LLC naming conventions
- Driver license state matching
- Auto Use code validity
- Status code appropriateness
"""

from typing import List

from app.schemas.application import GarageApplicationSchema
from app.schemas.validation import ValidationErrorSchema
from app.schemas.common import ErrorSeverity, AutoUseCode
from app.services.validation.validators.base import BaseValidator


class SemanticValidator(BaseValidator):
    """
    Layer 2: Semantic Validation
    
    Validates that field values make sense in the business context.
    Goes beyond format to check business meaning.
    """
    
    # Valid Auto Use codes
    VALID_AUTO_USE_CODES = {"A", "B", "C"}
    
    # Valid status codes and their meanings
    STATUS_CODES = {
        1: "Active owners, partners or officers and their spouses",
        2: "Inactive owners, partners or officers",
        3: "Inactive Spouses",
        4: "Salespersons, General Managers, Service Managers",
        5: "Mechanic",
        6: "Clerical",
        7: "Lot Person",
        8: "Contract Driver or Occasional Driver",
        9: "Inactive member of owner's, partner's or officer's household",
        10: "Other",
    }
    
    async def validate(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Run all semantic validations"""
        errors: List[ValidationErrorSchema] = []
        
        # LLC naming convention
        errors.extend(self._validate_llc_naming(application))
        
        # Driver validations
        errors.extend(self._validate_driver_semantics(application))
        
        # Experience explanation requirement
        errors.extend(self._validate_experience_explanation(application))
        
        # Policy period validity
        errors.extend(self._validate_policy_period(application))
        
        return errors
    
    def _validate_llc_naming(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Validate LLC business names include 'LLC' suffix"""
        errors = []
        
        entity_type = application.applicant.business_entity_type
        business_name = application.applicant.business_trade_name
        
        # entity_type might be a string or enum, handle both
        entity_type_str = entity_type.value if hasattr(entity_type, 'value') else str(entity_type) if entity_type else None
        if entity_type_str == "LLC" and business_name:
            name_upper = business_name.upper()
            if "LLC" not in name_upper and "L.L.C." not in name_upper:
                errors.append(self.create_error(
                    rule_id="SEM_LLC_NAMING",
                    severity=ErrorSeverity.ERROR,
                    field_path="applicant.business_trade_name",
                    question_reference="Business Entity",
                    page_number=1,
                    error_message=(
                        f"LLC business name '{business_name}' should include 'LLC' suffix"
                    ),
                    insurance_context=(
                        "The business name must exactly match the legal entity name "
                        "that will appear on the policy. LLC names must include the 'LLC' "
                        "designation to indicate the legal structure."
                    ),
                    suggestion="Add 'LLC' to the end of the business name.",
                ))
        
        return errors
    
    def _validate_driver_semantics(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Validate driver field semantics"""
        errors = []
        operation_state = application.applicant.state
        
        for i, driver in enumerate(application.drivers):
            # Check license state matches operation state
            if (driver.license_state and operation_state and 
                driver.license_state.upper() != operation_state.upper()):
                errors.append(self.create_error(
                    rule_id=f"SEM_DRIVER_STATE_{i}",
                    severity=ErrorSeverity.WARNING,
                    field_path=f"drivers[{i}].license_state",
                    question_reference="Q3",
                    page_number=2,
                    error_message=(
                        f"Driver {driver.name} has out-of-state license "
                        f"({driver.license_state}) - business operates in {operation_state}"
                    ),
                    insurance_context=(
                        "Out-of-state licensed drivers may not be able to oversee "
                        "test drives at the dealership location. This can indicate "
                        "potential issues with who is actually operating the business."
                    ),
                    suggestion="Verify this driver can legally operate at this location.",
                    is_red_flag=True,
                ))
            
            # Validate Auto Use code
            if driver.auto_use_code:
                code = driver.auto_use_code.value if hasattr(driver.auto_use_code, 'value') else str(driver.auto_use_code)
                if code not in self.VALID_AUTO_USE_CODES:
                    errors.append(self.create_error(
                        rule_id=f"SEM_AUTO_USE_CODE_{i}",
                        severity=ErrorSeverity.ERROR,
                        field_path=f"drivers[{i}].auto_use_code",
                        question_reference="Q3",
                        page_number=2,
                        error_message=(
                            f"Invalid Auto Use code '{code}' for {driver.name}. "
                            f"Must be A, B, or C."
                        ),
                        insurance_context=(
                            "Auto Use codes: A = Personal use of covered auto, "
                            "B = Business use only, C = Person to be excluded as driver."
                        ),
                        suggestion="Select A (personal), B (business), or C (excluded).",
                    ))
            
            # Validate status code
            if driver.status_code is not None:
                if driver.status_code < 1 or driver.status_code > 10:
                    errors.append(self.create_error(
                        rule_id=f"SEM_STATUS_CODE_{i}",
                        severity=ErrorSeverity.ERROR,
                        field_path=f"drivers[{i}].status_code",
                        question_reference="Q3",
                        page_number=2,
                        error_message=(
                            f"Invalid status code {driver.status_code} for {driver.name}. "
                            f"Must be 1-10."
                        ),
                        suggestion=f"Use a valid status code: {', '.join(f'{k}={v}' for k, v in list(self.STATUS_CODES.items())[:5])}...",
                    ))
            
            # CDL check for drivers marked with CDL
            if driver.has_cdl and not driver.driver_license_number:
                errors.append(self.create_error(
                    rule_id=f"SEM_CDL_NO_LICENSE_{i}",
                    severity=ErrorSeverity.WARNING,
                    field_path=f"drivers[{i}].driver_license_number",
                    question_reference="Q3",
                    page_number=2,
                    error_message=(
                        f"Driver {driver.name} is marked as having CDL but no "
                        f"license number is provided"
                    ),
                    suggestion="Provide the CDL number for verification.",
                ))
        
        return errors
    
    def _validate_experience_explanation(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Validate experience explanation is provided when required"""
        errors = []
        
        years_op = application.applicant.years_in_operation
        explanation = application.applicant.experience_explanation
        
        if years_op is not None and years_op < 3:
            if self.is_empty(explanation):
                errors.append(self.create_error(
                    rule_id="SEM_EXPERIENCE_EXPLANATION",
                    severity=ErrorSeverity.ERROR,
                    field_path="applicant.experience_explanation",
                    question_reference="Applicant Info",
                    page_number=1,
                    error_message=(
                        f"Less than 3 years in business ({years_op} years) requires "
                        f"prior experience explanation"
                    ),
                    insurance_context=(
                        "Underwriters need to assess risk for newer businesses. "
                        "Prior automotive industry experience, sales background, "
                        "or business management experience helps demonstrate capability."
                    ),
                    suggestion=(
                        "Explain prior relevant experience: automotive industry work, "
                        "sales experience, certifications, or business background."
                    ),
                ))
        
        return errors
    
    def _validate_policy_period(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Validate policy period makes sense"""
        errors = []
        
        start_date = application.applicant.policy_period_from
        end_date = application.applicant.policy_period_to
        
        if start_date and end_date:
            # Check end is after start
            if end_date <= start_date:
                errors.append(self.create_error(
                    rule_id="SEM_POLICY_PERIOD_ORDER",
                    severity=ErrorSeverity.ERROR,
                    field_path="applicant.policy_period_to",
                    question_reference="Policy Period",
                    page_number=1,
                    error_message="Policy end date must be after start date",
                    suggestion="Correct the policy period dates.",
                ))
            else:
                # Check for standard 12-month term
                from datetime import timedelta
                days_diff = (end_date - start_date).days
                
                if days_diff < 360 or days_diff > 370:
                    errors.append(self.create_error(
                        rule_id="SEM_POLICY_PERIOD_TERM",
                        severity=ErrorSeverity.INFO,
                        field_path="applicant.policy_period_to",
                        question_reference="Policy Period",
                        page_number=1,
                        error_message=(
                            f"Policy term is {days_diff} days. "
                            f"Standard term is 12 months (365 days)."
                        ),
                        suggestion="Verify policy term is correct.",
                    ))
        
        return errors
