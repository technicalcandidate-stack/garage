"""
YAML Rules Validator - Deterministic validation from YAML configuration.

This validator reads rules from validation_rules.yaml and applies them.
To update rules, edit the YAML file - no code changes needed!
"""

import logging
import yaml
import re
from datetime import datetime, date
from pathlib import Path
from typing import List, Dict, Any, Optional, Set

from app.services.validation.validators.base import BaseValidator
from app.schemas.application import GarageApplicationSchema
from app.schemas.validation import ValidationErrorSchema
from app.schemas.common import ErrorSeverity

logger = logging.getLogger(__name__)


class YAMLRulesValidator(BaseValidator):
    """
    Validates application data against rules defined in YAML configuration.
    
    Edit validation_rules.yaml to add/modify rules without code changes.
    """
    
    def __init__(self):
        self.rules_path = Path(__file__).parent.parent / "validation_rules.yaml"
        self.rules = self._load_rules()
        logger.info(f"YAMLRulesValidator loaded {self._count_rules()} rules from YAML")
    
    def _load_rules(self) -> Dict[str, Any]:
        """Load rules from YAML file."""
        try:
            if self.rules_path.exists():
                with open(self.rules_path, 'r') as f:
                    return yaml.safe_load(f) or {}
            else:
                logger.warning(f"Rules file not found: {self.rules_path}")
                return {}
        except Exception as e:
            logger.error(f"Failed to load YAML rules: {e}")
            return {}
    
    def _count_rules(self) -> int:
        """Count total number of rules loaded."""
        count = 0
        for section in self.rules.values():
            if isinstance(section, list):
                count += len(section)
            elif isinstance(section, dict):
                for subsection in section.values():
                    if isinstance(subsection, list):
                        count += len(subsection)
        return count
    
    async def validate(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Validate application against YAML rules."""
        if not self.rules:
            return []
        
        errors: List[ValidationErrorSchema] = []
        
        # Convert to dict for easier access
        app_data = application.model_dump() if hasattr(application, 'model_dump') else dict(application)
        flat_data = self._flatten_data(app_data)
        
        # 1. Required field validation
        errors.extend(self._validate_required_fields(flat_data))
        
        # 2. Type validation
        errors.extend(self._validate_types(flat_data))
        
        # 3. Cross-field validation
        errors.extend(self._validate_cross_field(flat_data))
        
        # 4. Red flag detection
        errors.extend(self._validate_red_flags(flat_data))
        
        # 5. State-specific rules
        state = flat_data.get("applicant.state", "")
        errors.extend(self._validate_state_rules(flat_data, state))
        
        # 6. Business rules
        errors.extend(self._validate_business_rules(flat_data))
        
        logger.info(f"YAML rules validation found {len(errors)} issues")
        return errors
    
    def _flatten_data(self, data: Dict[str, Any], prefix: str = "") -> Dict[str, Any]:
        """Flatten nested data for easier field access."""
        flat = {}
        for key, value in data.items():
            full_key = f"{prefix}.{key}" if prefix else key
            if isinstance(value, dict):
                flat.update(self._flatten_data(value, full_key))
            elif isinstance(value, list):
                flat[full_key] = value
                for i, item in enumerate(value):
                    if isinstance(item, dict):
                        flat.update(self._flatten_data(item, f"{full_key}.{i}"))
                    else:
                        flat[f"{full_key}.{i}"] = item
            else:
                flat[full_key] = value
        return flat
    
    def _get_value(self, flat_data: Dict[str, Any], field_path: str) -> Any:
        """Get value from flattened data."""
        return flat_data.get(field_path)
    
    def _is_empty(self, value: Any) -> bool:
        """Check if value is empty."""
        if value is None:
            return True
        if isinstance(value, str) and value.strip() == "":
            return True
        if isinstance(value, (list, dict)) and len(value) == 0:
            return True
        return False
    
    def _validate_required_fields(self, flat_data: Dict[str, Any]) -> List[ValidationErrorSchema]:
        """Validate required fields from YAML config."""
        errors = []
        required_config = self.rules.get("required_fields", {})
        
        for severity_level in ["critical", "error", "warning"]:
            fields = required_config.get(severity_level, [])
            severity = {
                "critical": ErrorSeverity.CRITICAL,
                "error": ErrorSeverity.ERROR,
                "warning": ErrorSeverity.WARNING,
            }.get(severity_level, ErrorSeverity.ERROR)
            
            for field_rule in fields:
                field_path = field_rule.get("field", "")
                message = field_rule.get("message", f"{field_path} is required")
                page = field_rule.get("page", 1)
                min_count = field_rule.get("min_count")
                
                value = self._get_value(flat_data, field_path)
                
                # Check min_count for lists
                if min_count is not None:
                    if isinstance(value, list):
                        if len(value) < min_count:
                            errors.append(self._create_error(
                                field_path, message, page, severity
                            ))
                    elif self._is_empty(value):
                        errors.append(self._create_error(
                            field_path, message, page, severity
                        ))
                elif self._is_empty(value):
                    errors.append(self._create_error(
                        field_path, message, page, severity
                    ))
        
        return errors
    
    def _validate_types(self, flat_data: Dict[str, Any]) -> List[ValidationErrorSchema]:
        """Validate field types from YAML config."""
        errors = []
        type_rules = self.rules.get("type_rules", {})
        
        # Date validation
        for rule in type_rules.get("dates", []):
            field = rule.get("field", "")
            value = self._get_value(flat_data, field)
            
            if not self._is_empty(value):
                parsed = self._parse_date(value)
                if parsed is None:
                    errors.append(self._create_error(
                        field,
                        f"Invalid date format for {field}",
                        1, ErrorSeverity.ERROR
                    ))
                else:
                    if rule.get("must_be_future") and parsed <= date.today():
                        errors.append(self._create_error(
                            field,
                            f"{field} must be a future date",
                            1, ErrorSeverity.WARNING
                        ))
                    if rule.get("must_be_past") and parsed >= date.today():
                        errors.append(self._create_error(
                            field,
                            f"{field} must be a past date",
                            1, ErrorSeverity.ERROR
                        ))
                    if rule.get("min_age"):
                        age = (date.today() - parsed).days // 365
                        if age < rule["min_age"]:
                            errors.append(self._create_error(
                                field,
                                f"Age must be at least {rule['min_age']} years",
                                1, ErrorSeverity.ERROR
                            ))
        
        # Number validation
        for rule in type_rules.get("numbers", []):
            field = rule.get("field", "")
            value = self._get_value(flat_data, field)
            
            if not self._is_empty(value):
                num = self._parse_number(value)
                if num is not None:
                    if rule.get("min") is not None and num < rule["min"]:
                        msg = rule.get("message", f"{field} must be at least {rule['min']}")
                        errors.append(self._create_error(
                            field, msg, 1, ErrorSeverity.ERROR
                        ))
                    if rule.get("max") is not None and num > rule["max"]:
                        errors.append(self._create_error(
                            field,
                            f"{field} must be at most {rule['max']}",
                            1, ErrorSeverity.ERROR
                        ))
        
        # State validation
        for rule in type_rules.get("state", []):
            field = rule.get("field", "")
            value = self._get_value(flat_data, field)
            valid_values = rule.get("valid_values", [])
            
            if not self._is_empty(value) and valid_values:
                if str(value).upper() not in valid_values:
                    errors.append(self._create_error(
                        field,
                        f"Invalid state code: {value}",
                        1, ErrorSeverity.ERROR
                    ))
        
        return errors
    
    def _validate_cross_field(self, flat_data: Dict[str, Any]) -> List[ValidationErrorSchema]:
        """Validate cross-field rules from YAML config."""
        errors = []
        cross_rules = self.rules.get("cross_field_rules", [])
        
        for rule in cross_rules:
            name = rule.get("name", "Cross-field validation")
            message = rule.get("message", "Cross-field validation failed")
            severity = self._parse_severity(rule.get("severity", "error"))
            skip_if_empty = rule.get("skip_if_empty", False)
            fields = rule.get("fields", [])
            
            # Check if we should skip due to empty fields
            if skip_if_empty:
                all_empty = True
                for field in fields:
                    if not field.endswith("*"):  # Skip wildcards
                        if not self._is_empty(self._get_value(flat_data, field)):
                            all_empty = False
                            break
                if all_empty:
                    continue
            
            # Special handling for known cross-field rules
            if "policy_period" in name.lower():
                start = self._parse_date(flat_data.get("applicant.policy_period_from"))
                end = self._parse_date(flat_data.get("applicant.policy_period_to"))
                if start and end and start >= end:
                    errors.append(self._create_error(
                        "applicant.policy_period", message, 1, severity
                    ))
            
            elif "percentage" in name.lower() or "sales" in name.lower():
                retail = self._parse_number(flat_data.get("sales_operations.retail_pct")) or 0
                wholesale = self._parse_number(flat_data.get("sales_operations.wholesale_pct")) or 0
                broker = self._parse_number(flat_data.get("sales_operations.broker_pct")) or 0
                
                if retail > 0 or wholesale > 0 or broker > 0:
                    total = retail + wholesale + broker
                    if abs(total - 100) > 0.1:
                        errors.append(self._create_error(
                            "sales_operations.breakdown",
                            f"Sales percentages total {total}% (should be 100%)",
                            4, severity
                        ))
            
            elif "experience" in name.lower():
                years = self._parse_number(flat_data.get("applicant.years_in_operation")) or 0
                explanation = flat_data.get("applicant.experience_explanation")
                
                if years < 3 and self._is_empty(explanation):
                    errors.append(self._create_error(
                        "applicant.experience_explanation", message, 1, severity
                    ))
        
        return errors
    
    def _validate_red_flags(self, flat_data: Dict[str, Any]) -> List[ValidationErrorSchema]:
        """Validate red flags from YAML config."""
        errors = []
        red_flags = self.rules.get("red_flags", [])
        
        for flag in red_flags:
            field = flag.get("field", "")
            trigger = flag.get("trigger_value")
            message = flag.get("message", f"Red flag: {field}")
            severity = self._parse_severity(flag.get("severity", "warning"))
            
            value = self._get_value(flat_data, field)
            
            # Check if value matches trigger
            if trigger is not None and not self._is_empty(value):
                triggered = False
                if isinstance(trigger, bool):
                    triggered = str(value).lower() in ['true', 'yes', '1'] if trigger else str(value).lower() in ['false', 'no', '0']
                else:
                    triggered = str(value).lower() == str(trigger).lower()
                
                if triggered:
                    errors.append(self._create_error(
                        field, message, 3, severity, is_red_flag=True
                    ))
        
        return errors
    
    def _validate_state_rules(self, flat_data: Dict[str, Any], state: str) -> List[ValidationErrorSchema]:
        """Validate state-specific rules from YAML config."""
        errors = []
        state_rules = self.rules.get("state_rules", {})
        
        state_upper = str(state).upper().strip()
        rules_for_state = state_rules.get(state_upper, [])
        
        for rule in rules_for_state:
            message = rule.get("message", rule.get("rule", ""))
            severity = self._parse_severity(rule.get("severity", "info"))
            
            errors.append(self._create_error(
                f"state.{state_upper}", message, 6, severity
            ))
        
        return errors
    
    def _validate_business_rules(self, flat_data: Dict[str, Any]) -> List[ValidationErrorSchema]:
        """Validate business rules from YAML config."""
        errors = []
        business_rules = self.rules.get("business_rules", [])
        
        for rule in business_rules:
            name = rule.get("name", "")
            message = rule.get("message", "")
            severity = self._parse_severity(rule.get("severity", "warning"))
            
            # Handle specific business rules
            if "loss history" in name.lower():
                no_losses = flat_data.get("insurance_history.no_known_losses")
                losses = flat_data.get("insurance_history.losses")
                
                if no_losses is False and self._is_empty(losses):
                    errors.append(self._create_error(
                        "insurance_history.losses", message, 2, severity
                    ))
            
            elif "dealer license" in name.lower():
                has_license = flat_data.get("sales_operations.has_dealer_license")
                gross_sales = self._parse_number(flat_data.get("underwriting.gross_receipts_sales")) or 0
                
                if gross_sales > 0 and not has_license:
                    errors.append(self._create_error(
                        "sales_operations.has_dealer_license", message, 4, severity
                    ))
        
        return errors
    
    def _parse_date(self, value: Any) -> Optional[date]:
        """Parse date from various formats."""
        if value is None:
            return None
        if isinstance(value, date):
            return value
        if isinstance(value, datetime):
            return value.date()
        
        formats = ["%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%m-%d-%Y", "%m-%d-%y"]
        for fmt in formats:
            try:
                return datetime.strptime(str(value).strip(), fmt).date()
            except ValueError:
                continue
        return None
    
    def _parse_number(self, value: Any) -> Optional[float]:
        """Parse number from various formats."""
        if value is None:
            return None
        try:
            cleaned = re.sub(r'[^\d.-]', '', str(value))
            return float(cleaned) if cleaned else None
        except (ValueError, TypeError):
            return None
    
    def _parse_severity(self, severity: str) -> ErrorSeverity:
        """Parse severity string to enum."""
        return {
            "critical": ErrorSeverity.CRITICAL,
            "error": ErrorSeverity.ERROR,
            "warning": ErrorSeverity.WARNING,
            "info": ErrorSeverity.INFO,
        }.get(severity.lower(), ErrorSeverity.ERROR)
    
    def _create_error(
        self,
        field_path: str,
        message: str,
        page: int,
        severity: ErrorSeverity,
        is_red_flag: bool = False
    ) -> ValidationErrorSchema:
        """Create validation error."""
        return ValidationErrorSchema(
            rule_id=f"YAML_{field_path.upper().replace('.', '_')}",
            severity=severity,
            field_path=field_path,
            page_number=page,
            error_message=message,
            suggestion="Review and correct this field.",
            is_red_flag=is_red_flag,
            actions={
                "go_to_field": True,
                "add_explanation": is_red_flag,
                "escalate": severity == ErrorSeverity.CRITICAL
            }
        )
