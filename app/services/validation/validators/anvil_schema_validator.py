"""
Anvil Schema Validator - Schema-driven validation based on Anvil form schema.

This validator automatically generates validation rules from the Anvil schema,
ensuring type safety, required field validation, and business rule enforcement.
"""

import json
import logging
import re
from datetime import datetime, date
from decimal import Decimal
from pathlib import Path
from typing import List, Dict, Any, Optional, Set

from app.services.validation.validators.base import BaseValidator
from app.schemas.application import GarageApplicationSchema
from app.schemas.validation import ValidationErrorSchema
from app.schemas.common import ErrorSeverity

logger = logging.getLogger(__name__)

# Valid US state codes
US_STATE_CODES: Set[str] = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA",
    "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD",
    "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ",
    "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC",
    "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY", "DC"
}


class AnvilSchemaValidator(BaseValidator):
    """
    Validates extracted data against the Anvil form schema.
    
    Provides:
    - Type validation (date, integer, dollar, percent, phone, etc.)
    - Required field validation
    - Range validation (min/max values)
    - Radio group option validation
    - Conditional field validation
    - Red flag detection
    """
    
    def __init__(self):
        self.schema_path = Path(__file__).parent.parent / "anvil_form_schema.json"
        self.schema = self._load_schema()
        self.field_map = self._build_field_map()
        logger.info(f"AnvilSchemaValidator initialized with {len(self.schema)} field definitions")
    
    def _load_schema(self) -> List[Dict[str, Any]]:
        """Load the Anvil schema from JSON file."""
        try:
            if self.schema_path.exists():
                with open(self.schema_path, 'r') as f:
                    return json.load(f)
            else:
                logger.warning(f"Anvil schema not found at {self.schema_path}")
                return []
        except Exception as e:
            logger.error(f"Failed to load Anvil schema: {e}")
            return []
    
    def _build_field_map(self) -> Dict[str, Dict[str, Any]]:
        """Build a map of field ID to field definition for quick lookup."""
        return {field["id"]: field for field in self.schema}
    
    async def validate(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """
        Validate application data against Anvil schema.
        
        Args:
            application: The application data to validate
            
        Returns:
            List of validation errors found
        """
        if not self.schema:
            logger.warning("No Anvil schema loaded, skipping schema validation")
            return []
        
        errors: List[ValidationErrorSchema] = []
        
        # Convert application to dict for easier access
        app_data = application.model_dump() if hasattr(application, 'model_dump') else dict(application)
        
        # Flatten the data for field lookup
        flat_data = self._flatten_data(app_data)
        
        logger.info(f"Running Anvil schema validation on {len(flat_data)} extracted fields")
        
        for field_def in self.schema:
            field_id = field_def["id"]
            field_name = field_def["name"]
            field_type = field_def["type"]
            page_num = field_def.get("pageNum", 0) + 1  # Convert to 1-indexed
            is_required = field_def.get("required", False)
            
            # Get the value from extracted data
            value = self._get_field_value(flat_data, field_id, field_def)
            
            # Check required fields
            if is_required and self._is_empty(value):
                # Check if there's a conditional requirement
                conditional = field_def.get("conditionalOn")
                if conditional:
                    cond_field = conditional.get("field")
                    cond_value = conditional.get("value")
                    actual_cond_value = self._get_field_value(flat_data, cond_field, {})
                    
                    # Only error if condition is met
                    if str(actual_cond_value).lower() == str(cond_value).lower():
                        errors.append(self._create_error(
                            field_id=field_id,
                            field_name=field_name,
                            page_num=page_num,
                            severity=ErrorSeverity.ERROR,
                            message=f"{field_name} is required when {cond_field} is '{cond_value}'",
                            suggestion=f"Please provide {field_name}."
                        ))
                else:
                    errors.append(self._create_error(
                        field_id=field_id,
                        field_name=field_name,
                        page_num=page_num,
                        severity=ErrorSeverity.ERROR,
                        message=f"Required field missing: {field_name}",
                        suggestion=f"Please provide {field_name}."
                    ))
                continue
            
            # Skip type validation for empty optional fields
            if self._is_empty(value):
                continue
            
            # Type validation
            type_error = self._validate_type(value, field_def)
            if type_error:
                errors.append(self._create_error(
                    field_id=field_id,
                    field_name=field_name,
                    page_num=page_num,
                    severity=ErrorSeverity.ERROR,
                    message=type_error,
                    suggestion=f"Please correct the format of {field_name}."
                ))
                continue
            
            # Range validation
            range_error = self._validate_range(value, field_def)
            if range_error:
                errors.append(self._create_error(
                    field_id=field_id,
                    field_name=field_name,
                    page_num=page_num,
                    severity=ErrorSeverity.WARNING,
                    message=range_error,
                    suggestion=f"Please verify the value for {field_name}."
                ))
            
            # Radio group option validation
            if field_type == "radioGroup":
                options = field_def.get("options", [])
                if options and str(value) not in [str(o) for o in options]:
                    errors.append(self._create_error(
                        field_id=field_id,
                        field_name=field_name,
                        page_num=page_num,
                        severity=ErrorSeverity.ERROR,
                        message=f"{field_name} has invalid value '{value}'. Must be one of: {', '.join(options)}",
                        suggestion=f"Select a valid option for {field_name}."
                    ))
            
            # Red flag detection
            red_flag_value = field_def.get("redFlagValue")
            if red_flag_value and str(value).lower() == str(red_flag_value).lower():
                errors.append(self._create_error(
                    field_id=field_id,
                    field_name=field_name,
                    page_num=page_num,
                    severity=ErrorSeverity.WARNING,
                    message=f"Red flag: {field_name} is marked as '{value}'",
                    suggestion="This may require additional review or explanation.",
                    is_red_flag=True
                ))
        
        # Cross-field validations
        cross_errors = self._validate_cross_field(flat_data)
        errors.extend(cross_errors)
        
        logger.info(f"Anvil schema validation found {len(errors)} issues")
        return errors
    
    def _flatten_data(self, data: Dict[str, Any], prefix: str = "") -> Dict[str, Any]:
        """Flatten nested data structure for easier field lookup."""
        flat = {}
        
        for key, value in data.items():
            full_key = f"{prefix}.{key}" if prefix else key
            
            if isinstance(value, dict):
                flat.update(self._flatten_data(value, full_key))
            elif isinstance(value, list):
                for i, item in enumerate(value):
                    if isinstance(item, dict):
                        flat.update(self._flatten_data(item, f"{full_key}.{i}"))
                    else:
                        flat[f"{full_key}.{i}"] = item
            else:
                flat[full_key] = value
        
        return flat
    
    def _get_field_value(
        self,
        flat_data: Dict[str, Any],
        field_id: str,
        field_def: Dict[str, Any]
    ) -> Any:
        """Get field value from flattened data, handling Anvil ID to schema path mapping."""
        
        # Direct lookup by Anvil ID
        if field_id in flat_data:
            return flat_data[field_id]
        
        # Map Anvil field IDs to schema paths (comprehensive mapping)
        anvil_to_schema = {
            # Applicant Information
            "policyPeriodStartDate": "applicant.policy_period_from",
            "policyPeriodEndDate": "applicant.policy_period_to",
            "businessTradeName": "applicant.business_trade_name",
            "businessMailingAddress": "applicant.mailing_address",
            "state": "applicant.state",
            "phone": "applicant.phone",
            "yearsBusinessInOperation": "applicant.years_in_operation",
            "yearsOfExperienceInField": "applicant.years_experience",
            "priorExperienceAndSpecializedTraining": "applicant.experience_explanation",
            "descriptionOfOperations": "applicant.description_of_ops",
            "businessEntityType": "applicant.business_entity_type",
            "websiteAddress": "applicant.website",
            "inspectionContactPersonAndPhone": "applicant.inspection_contact",
            
            # Underwriting / Gross Receipts
            "totalGrossReceiptsDealerSales": "underwriting.gross_receipts_sales",
            "totalGrossReceiptsServiceRepairs": "underwriting.gross_receipts_service",
            "privatePassengerAutosRepairPercent": "operations_breakdown.private_passenger_repair_pct",
            "privatePassengerAutosSalesPercent": "operations_breakdown.private_passenger_sales_pct",
            
            # Insurance History
            "currentCarrierName": "insurance_history.current_carrier",
            "currentCarrierPolicyYear": "insurance_history.policy_year",
            "currentCarrierPremium": "insurance_history.premium",
            "lossHistorySelection": "insurance_history.no_known_losses",
            "insuranceCancelledOrRefused": "insurance_history.cancelled_or_refused",
            
            # Driver-related questions
            "allDriversValidLicense": "drivers_info.all_valid_licenses",
            "useContractOrOccasionalDrivers": "drivers_info.uses_contract_drivers",
            
            # Risk Factors
            "vehiclesLoanedToCustomers": "risk_factors.loans_vehicles",
            "firearmsKeptOnPremises": "risk_factors.has_firearms",
            "dogsOnPremises": "risk_factors.has_dogs",
            "conductTowingOperations": "towing_operations.conducts_towing",
            "question21ParkCustomerVehiclesOnStreet": "risk_factors.parks_on_street",
            
            # Sales Operations
            "question24HaveDealersLicense": "sales_operations.has_dealer_license",
            "question24LicensedStates": "sales_operations.licensed_states",
            "question25RetailPercentage": "sales_operations.retail_pct",
            "question25WholesalePercentage": "sales_operations.wholesale_pct",
            "question25BrokerPercentage": "sales_operations.broker_pct",
            "vehiclesSoldPerYear": "sales_operations.annual_sales",
            "sellSalvageOrTotalLoss": "sales_operations.sells_salvage",
            "rideAlongOnTestDrives": "sales_operations.ride_along_test_drives",
            "verifyDriversLicense": "sales_operations.verifies_license",
            "allowExtendedTestDrives": "sales_operations.allows_extended_test_drives",
            
            # Service Operations
            "sellGasoline": "service_operations.sells_gasoline",
            "gallonsSoldAnnually": "service_operations.gallons_annually",
            
            # Coverage
            "liabilityLimitPerAccident": "coverage.liability_per_accident",
            "liabilityLimitAggregate": "coverage.liability_aggregate",
            "medicalPaymentsLimitAmount": "coverage.medical_payments",
            "garagekeepersLocation1TotalLotLimit": "garagekeepers.location1_limit",
        }
        
        # Also check alternative paths (some data may be extracted differently)
        alternative_paths = {
            "businessMailingAddress": ["applicant.mailing_address", "applicant.address", "applicant.street_address"],
            "lossHistorySelection": ["insurance_history.no_known_losses", "insurance_history.loss_history"],
            "liabilityLimitPerAccident": ["coverage.liability_per_accident", "coverage.liability_coverage_limit"],
        }
        
        # Try primary mapping
        schema_path = anvil_to_schema.get(field_id)
        if schema_path and schema_path in flat_data:
            return flat_data[schema_path]
        
        # Try alternative paths
        if field_id in alternative_paths:
            for alt_path in alternative_paths[field_id]:
                if alt_path in flat_data:
                    return flat_data[alt_path]
        
        # Handle location fields
        if field_def.get("locationField"):
            loc_num = field_def.get("locationNumber", 1) - 1
            if field_id.startswith("garageOperationLocation"):
                # Try multiple location address paths
                for path in [f"locations.{loc_num}.address", f"locations.{loc_num}.full_address"]:
                    if path in flat_data:
                        return flat_data[path]
        
        # Handle driver fields
        if field_def.get("driverField"):
            row = field_def.get("row", 1) - 1
            if "Name" in field_id:
                return flat_data.get(f"drivers.{row}.name")
            elif "dateOfBirth" in field_id:
                return flat_data.get(f"drivers.{row}.date_of_birth")
            elif "LicenseNumber" in field_id:
                return flat_data.get(f"drivers.{row}.license_number")
            elif "stateOfLicense" in field_id:
                return flat_data.get(f"drivers.{row}.license_state")
        
        # Check if there are any drivers/locations at all
        if field_id == "garageOperationLocation1":
            # Check if locations list exists and has items
            for key in flat_data:
                if key.startswith("locations.0."):
                    return flat_data.get("locations.0.address")
        
        return None
    
    def _is_empty(self, value: Any) -> bool:
        """Check if a value is empty/null."""
        if value is None:
            return True
        if isinstance(value, str) and value.strip() == "":
            return True
        if isinstance(value, (list, dict)) and len(value) == 0:
            return True
        return False
    
    def _validate_type(self, value: Any, field_def: Dict[str, Any]) -> Optional[str]:
        """Validate value matches expected type. Returns error message or None."""
        field_type = field_def["type"]
        field_name = field_def["name"]
        
        try:
            if field_type == "integer":
                if not self._is_integer(value):
                    return f"{field_name} must be a whole number"
            
            elif field_type == "dollar":
                if not self._is_numeric(value):
                    return f"{field_name} must be a valid dollar amount"
            
            elif field_type == "percent":
                num_value = self._parse_number(value)
                if num_value is None:
                    return f"{field_name} must be a valid percentage"
                if num_value < 0 or num_value > 100:
                    return f"{field_name} must be between 0 and 100"
            
            elif field_type == "date":
                if not self._is_valid_date(value):
                    return f"{field_name} must be a valid date"
                
                # Check date constraints
                if field_def.get("mustBePast"):
                    parsed = self._parse_date(value)
                    if parsed and parsed > date.today():
                        return f"{field_name} must be a past date"
                
                if field_def.get("minAge"):
                    parsed = self._parse_date(value)
                    if parsed:
                        age = (date.today() - parsed).days // 365
                        if age < field_def["minAge"]:
                            return f"{field_name} indicates age under {field_def['minAge']} years"
            
            elif field_type == "phone":
                if not self._is_valid_phone(value):
                    return f"{field_name} must be a valid phone number"
            
            elif field_type in ["usState", "usAddress"]:
                if field_type == "usState":
                    if not self._is_valid_state(value):
                        return f"{field_name} must be a valid US state code"
            
            elif field_type == "checkbox":
                if not isinstance(value, bool) and str(value).lower() not in ['yes', 'no', 'true', 'false', '1', '0']:
                    return f"{field_name} must be a boolean value"
            
            elif field_type == "yesNo":
                if str(value).lower() not in ['yes', 'no', 'y', 'n', 'true', 'false']:
                    return f"{field_name} must be Yes or No"
        
        except Exception as e:
            logger.debug(f"Type validation error for {field_name}: {e}")
            return f"{field_name} has an invalid format"
        
        return None
    
    def _validate_range(self, value: Any, field_def: Dict[str, Any]) -> Optional[str]:
        """Validate value is within expected range. Returns error message or None."""
        field_name = field_def["name"]
        
        # Min/max validation
        min_val = field_def.get("min")
        max_val = field_def.get("max")
        exact_val = field_def.get("exactValue")
        
        num_value = self._parse_number(value)
        
        if num_value is not None:
            if min_val is not None and num_value < min_val:
                return f"{field_name} must be at least {min_val}"
            
            if max_val is not None and num_value > max_val:
                return f"{field_name} must be at most {max_val}"
            
            if exact_val is not None and num_value != exact_val:
                custom_msg = field_def.get("errorMessage")
                return custom_msg or f"{field_name} must equal {exact_val}"
        
        return None
    
    def _validate_cross_field(self, flat_data: Dict[str, Any]) -> List[ValidationErrorSchema]:
        """Validate cross-field relationships."""
        errors = []
        
        # Policy period: start must be before end
        start_date = self._parse_date(flat_data.get("applicant.policy_period_from"))
        end_date = self._parse_date(flat_data.get("applicant.policy_period_to"))
        
        if start_date and end_date and start_date >= end_date:
            errors.append(self._create_error(
                field_id="policyPeriod",
                field_name="Policy Period",
                page_num=1,
                severity=ErrorSeverity.ERROR,
                message="Policy start date must be before end date",
                suggestion="Verify the policy period dates are correct."
            ))
        
        # Retail + Wholesale + Broker should = 100%
        retail = self._parse_number(flat_data.get("sales_operations.retail_pct")) or 0
        wholesale = self._parse_number(flat_data.get("sales_operations.wholesale_pct")) or 0
        broker = self._parse_number(flat_data.get("sales_operations.broker_pct")) or 0
        
        if retail > 0 or wholesale > 0 or broker > 0:
            total = retail + wholesale + broker
            if abs(total - 100) > 0.1:
                errors.append(self._create_error(
                    field_id="salesBreakdown",
                    field_name="Sales Breakdown",
                    page_num=4,
                    severity=ErrorSeverity.WARNING,
                    message=f"Retail + Wholesale + Broker = {total}% (should be 100%)",
                    suggestion="Verify the sales percentage breakdown totals 100%."
                ))
        
        # At least one location required (unless 100% mobile)
        has_location = bool(flat_data.get("locations.0.address"))
        is_mobile = flat_data.get("locations.0.is_mobile_only", False)
        
        if not has_location and not is_mobile:
            errors.append(self._create_error(
                field_id="locations",
                field_name="Garage Locations",
                page_num=2,
                severity=ErrorSeverity.ERROR,
                message="At least one garage location is required",
                suggestion="Add a location address or mark as 100% mobile operation."
            ))
        
        return errors
    
    def _is_integer(self, value: Any) -> bool:
        """Check if value is an integer."""
        try:
            if isinstance(value, bool):
                return False
            int(str(value).replace(",", "").replace("$", "").strip())
            return True
        except (ValueError, TypeError):
            return False
    
    def _is_numeric(self, value: Any) -> bool:
        """Check if value is numeric."""
        try:
            cleaned = re.sub(r'[^\d.-]', '', str(value))
            float(cleaned)
            return True
        except (ValueError, TypeError):
            return False
    
    def _parse_number(self, value: Any) -> Optional[float]:
        """Parse a number from various formats."""
        if value is None:
            return None
        try:
            cleaned = re.sub(r'[^\d.-]', '', str(value))
            return float(cleaned) if cleaned else None
        except (ValueError, TypeError):
            return None
    
    def _is_valid_date(self, value: Any) -> bool:
        """Check if value is a valid date."""
        return self._parse_date(value) is not None
    
    def _parse_date(self, value: Any) -> Optional[date]:
        """Parse date from various formats."""
        if value is None:
            return None
        
        if isinstance(value, date):
            return value
        
        if isinstance(value, datetime):
            return value.date()
        
        str_value = str(value).strip()
        
        formats = [
            "%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y",
            "%d-%m-%Y", "%m-%d-%Y", "%m-%d-%y",
            "%B %d, %Y", "%b %d, %Y"
        ]
        
        for fmt in formats:
            try:
                return datetime.strptime(str_value, fmt).date()
            except ValueError:
                continue
        
        return None
    
    def _is_valid_phone(self, value: Any) -> bool:
        """Check if value is a valid phone number."""
        if value is None:
            return False
        
        # Remove all non-digits
        digits = re.sub(r'\D', '', str(value))
        
        # US phone: 10 digits, or 11 starting with 1
        return len(digits) == 10 or (len(digits) == 11 and digits[0] == '1')
    
    def _is_valid_state(self, value: Any) -> bool:
        """Check if value is a valid US state code."""
        if value is None:
            return False
        return str(value).upper().strip() in US_STATE_CODES
    
    def _create_error(
        self,
        field_id: str,
        field_name: str,
        page_num: int,
        severity: ErrorSeverity,
        message: str,
        suggestion: str,
        is_red_flag: bool = False
    ) -> ValidationErrorSchema:
        """Create a validation error schema."""
        return ValidationErrorSchema(
            rule_id=f"ANVIL_{field_id.upper()}",
            severity=severity,
            field_path=field_id,
            question_reference=field_name,
            page_number=page_num,
            error_message=message,
            suggestion=suggestion,
            is_red_flag=is_red_flag,
            actions={
                "go_to_field": True,
                "add_explanation": is_red_flag,
                "attach_document": False,
                "acknowledge": False,
                "escalate": severity == ErrorSeverity.CRITICAL
            }
        )
