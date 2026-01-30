"""
Syntactic Validator - Layer 1

Validates:
- Required field presence
- Data type correctness
- Format validation (phone, zip, VIN, etc.)
- Range validation
"""

import re
from typing import List, Tuple
from decimal import Decimal

from app.schemas.application import GarageApplicationSchema
from app.schemas.validation import ValidationErrorSchema
from app.schemas.common import ErrorSeverity
from app.services.validation.validators.base import BaseValidator


class SyntacticValidator(BaseValidator):
    """
    Layer 1: Syntactic Validation
    
    Checks for required fields, correct data types, and proper formats.
    This is the most basic validation layer.
    """
    
    # Required fields: (field_path, label, question_reference, page_number)
    REQUIRED_FIELDS: List[Tuple[str, str, str, int]] = [
        ("applicant.business_trade_name", "Business Trade Name", "Applicant Info", 1),
        ("applicant.mailing_address", "Mailing Address", "Applicant Info", 1),
        ("applicant.city", "City", "Applicant Info", 1),
        ("applicant.state", "State", "Applicant Info", 1),
        ("applicant.zip_code", "Zip Code", "Applicant Info", 1),
        ("applicant.phone", "Phone", "Applicant Info", 1),
        ("applicant.policy_period_from", "Policy Start Date", "Policy Period", 1),
        ("applicant.policy_period_to", "Policy End Date", "Policy Period", 1),
        ("applicant.years_in_operation", "Years in Operation", "Applicant Info", 1),
        ("applicant.years_experience", "Years of Experience", "Applicant Info", 1),
        ("applicant.description_of_ops", "Description of Operations", "Applicant Info", 1),
        ("applicant.business_entity_type", "Business Entity Type", "Applicant Info", 1),
    ]
    
    # Insurance context for required fields
    FIELD_CONTEXT = {
        "applicant.business_trade_name": 
            "The business name must exactly match the legal entity name "
            "that will appear on the policy. Mismatched names can cause claim denials.",
        "applicant.policy_period_from":
            "Policy start date should be 1-2 days before current policy expiration "
            "to avoid coverage gaps. A lapse in coverage is a red flag for underwriters.",
        "applicant.policy_period_to":
            "Standard garage policies are 12-month terms.",
        "applicant.state":
            "State determines applicable regulations, fraud statements, "
            "and distance thresholds for Q30.",
        "applicant.years_in_operation":
            "If less than 3 years in business, prior experience explanation is required.",
    }
    
    async def validate(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Run all syntactic validations"""
        errors: List[ValidationErrorSchema] = []
        
        # Check required fields
        errors.extend(self._validate_required_fields(application))
        
        # Check formats
        errors.extend(self._validate_formats(application))
        
        # Check at least one driver
        errors.extend(self._validate_drivers_exist(application))
        
        # Check at least one location (unless mobile)
        errors.extend(self._validate_locations(application))
        
        # Check numeric ranges
        errors.extend(self._validate_ranges(application))
        
        return errors
    
    def _validate_required_fields(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Check all required fields are present"""
        errors = []
        
        for field_path, label, question, page in self.REQUIRED_FIELDS:
            value = self.get_nested_value(application, field_path)
            
            if self.is_empty(value):
                errors.append(self.create_error(
                    rule_id=f"REQ_{field_path.upper().replace('.', '_')}",
                    severity=ErrorSeverity.ERROR,
                    field_path=field_path,
                    question_reference=question,
                    page_number=page,
                    error_message=f"Required field is missing: {label}",
                    insurance_context=self.FIELD_CONTEXT.get(field_path),
                    suggestion=f"Please provide the {label}.",
                ))
        
        return errors
    
    def _validate_formats(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Validate field formats"""
        errors = []
        
        # Zip code format (5 digits or 5+4)
        zip_code = application.applicant.zip_code
        if zip_code and not re.match(r'^\d{5}(-\d{4})?$', zip_code):
            errors.append(self.create_error(
                rule_id="FORMAT_ZIP_CODE",
                severity=ErrorSeverity.ERROR,
                field_path="applicant.zip_code",
                question_reference="Applicant Info",
                page_number=1,
                error_message=f"Invalid zip code format: '{zip_code}'. Expected: 12345 or 12345-6789",
                suggestion="Enter a valid 5-digit or 9-digit zip code.",
            ))
        
        # State code format (2 letters)
        state = application.applicant.state
        if state and not re.match(r'^[A-Z]{2}$', state.upper()):
            errors.append(self.create_error(
                rule_id="FORMAT_STATE_CODE",
                severity=ErrorSeverity.ERROR,
                field_path="applicant.state",
                question_reference="Applicant Info",
                page_number=1,
                error_message=f"Invalid state code: '{state}'. Must be 2-letter abbreviation.",
                suggestion="Enter a valid 2-letter state code (e.g., TX, CA, NY).",
            ))
        
        # Phone format (basic check)
        phone = application.applicant.phone
        if phone:
            digits = re.sub(r'[^\d]', '', phone)
            if len(digits) < 10:
                errors.append(self.create_error(
                    rule_id="FORMAT_PHONE",
                    severity=ErrorSeverity.WARNING,
                    field_path="applicant.phone",
                    question_reference="Applicant Info",
                    page_number=1,
                    error_message=f"Phone number may be incomplete: '{phone}'",
                    suggestion="Enter a complete phone number with area code.",
                ))
        
        # Website format (if provided)
        website = application.applicant.website
        if website and not re.match(r'^https?://|^www\.', website, re.IGNORECASE):
            errors.append(self.create_error(
                rule_id="FORMAT_WEBSITE",
                severity=ErrorSeverity.INFO,
                field_path="applicant.website",
                question_reference="Applicant Info",
                page_number=1,
                error_message=f"Website URL may be incomplete: '{website}'",
                suggestion="Include the full URL (e.g., http://www.example.com).",
            ))
        
        # Driver license states
        for i, driver in enumerate(application.drivers):
            if driver.license_state and not re.match(r'^[A-Z]{2}$', driver.license_state.upper()):
                errors.append(self.create_error(
                    rule_id=f"FORMAT_DRIVER_LICENSE_STATE_{i}",
                    severity=ErrorSeverity.ERROR,
                    field_path=f"drivers[{i}].license_state",
                    question_reference="Q3",
                    page_number=2,
                    error_message=f"Invalid license state for {driver.name}: '{driver.license_state}'",
                    suggestion="Enter a valid 2-letter state code.",
                ))
        
        return errors
    
    def _validate_drivers_exist(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Ensure at least one driver is listed"""
        errors = []
        
        if not application.drivers or len(application.drivers) == 0:
            errors.append(self.create_error(
                rule_id="REQ_DRIVERS",
                severity=ErrorSeverity.CRITICAL,
                field_path="drivers",
                question_reference="Q3",
                page_number=2,
                error_message="At least one driver/owner must be listed",
                insurance_context=(
                    "ALL persons who may drive vehicles must be listed, including owners, "
                    "employees, family members, and contract drivers. Failure to report "
                    "all persons may result in coverage being denied or reduced."
                ),
                suggestion="Add all owners and employees who may drive vehicles.",
            ))
        else:
            # Check each driver has required fields
            for i, driver in enumerate(application.drivers):
                if self.is_empty(driver.name):
                    errors.append(self.create_error(
                        rule_id=f"REQ_DRIVER_NAME_{i}",
                        severity=ErrorSeverity.ERROR,
                        field_path=f"drivers[{i}].name",
                        question_reference="Q3",
                        page_number=2,
                        error_message=f"Driver #{i+1} is missing a name",
                        suggestion="Provide the driver's full name.",
                    ))
        
        return errors
    
    def _validate_locations(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Validate location information"""
        errors = []
        
        # Check if any location exists or if mobile only
        has_locations = application.locations and len(application.locations) > 0
        is_mobile = any(loc.is_mobile_only for loc in application.locations) if has_locations else False
        
        if not has_locations:
            errors.append(self.create_error(
                rule_id="REQ_LOCATIONS",
                severity=ErrorSeverity.ERROR,
                field_path="locations",
                question_reference="Q5",
                page_number=3,
                error_message="At least one location is required (or mark as 100% Mobile)",
                insurance_context="Each garage location needs to be listed for proper coverage.",
                suggestion="Add your garage location address or mark as Mobile Only.",
            ))
        elif not is_mobile:
            # Validate each location has address
            for i, location in enumerate(application.locations):
                if not location.is_mobile_only and self.is_empty(location.address):
                    errors.append(self.create_error(
                        rule_id=f"REQ_LOCATION_ADDRESS_{i}",
                        severity=ErrorSeverity.ERROR,
                        field_path=f"locations[{i}].address",
                        question_reference="Q5",
                        page_number=3,
                        error_message=f"Location #{location.location_number} is missing an address",
                        suggestion="Provide the full address including zip code.",
                    ))
        
        return errors
    
    def _validate_ranges(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Validate numeric values are in acceptable ranges"""
        errors = []
        
        # Years in operation should be reasonable
        years_op = application.applicant.years_in_operation
        if years_op is not None and years_op > 100:
            errors.append(self.create_error(
                rule_id="RANGE_YEARS_OPERATION",
                severity=ErrorSeverity.WARNING,
                field_path="applicant.years_in_operation",
                question_reference="Applicant Info",
                page_number=1,
                error_message=f"Years in operation ({years_op}) seems unusually high",
                suggestion="Verify this is correct.",
            ))
        
        # Experience should be >= years in operation
        years_exp = application.applicant.years_experience
        if years_op is not None and years_exp is not None and years_exp < years_op:
            errors.append(self.create_error(
                rule_id="RANGE_EXPERIENCE_VS_OPERATION",
                severity=ErrorSeverity.WARNING,
                field_path="applicant.years_experience",
                question_reference="Applicant Info",
                page_number=1,
                error_message=(
                    f"Years of experience ({years_exp}) is less than years in operation ({years_op})"
                ),
                insurance_context="Experience should typically be equal to or greater than years in operation.",
                suggestion="Verify these values are correct.",
            ))
        
        # Liability limits should be reasonable
        liability = application.coverage.liability_per_accident
        if liability is not None and liability < Decimal('100000'):
            errors.append(self.create_error(
                rule_id="RANGE_LIABILITY_LOW",
                severity=ErrorSeverity.WARNING,
                field_path="coverage.liability_per_accident",
                question_reference="Coverage",
                page_number=7,
                error_message=f"Liability limit (${liability:,.0f}) may be insufficient for garage operations",
                insurance_context="Most garage operations require higher liability limits due to vehicle exposure.",
                suggestion="Consider higher liability limits (typically $500,000+).",
            ))
        
        return errors
