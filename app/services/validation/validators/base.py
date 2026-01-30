"""
Base validator class for all validation layers.

All validators inherit from this class and implement the validate method.
"""

from abc import ABC, abstractmethod
from typing import List, Any, Optional, Dict

from app.schemas.application import GarageApplicationSchema
from app.schemas.validation import ValidationErrorSchema
from app.schemas.common import ErrorSeverity


class BaseValidator(ABC):
    """
    Abstract base class for all validators.
    
    Each validator implements a specific validation layer:
    - Syntactic: Required fields, data types, formats
    - Semantic: Business meaning, conventions
    - Cross-Field: Field interdependencies
    - Business Logic: Insurance domain rules
    - Red Flags: Critical underwriting concerns
    - State-Specific: State regulations
    """
    
    @abstractmethod
    async def validate(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """
        Validate the application and return any errors found.
        
        Args:
            application: The garage application to validate
            
        Returns:
            List of validation errors found
        """
        pass
    
    def get_nested_value(self, obj: Any, path: str) -> Any:
        """
        Get value from nested object using dot notation path.
        
        Args:
            obj: Object to traverse
            path: Dot-notation path (e.g., "applicant.business_trade_name")
            
        Returns:
            Value at path or None if not found
        """
        parts = path.split(".")
        current = obj
        
        for part in parts:
            if current is None:
                return None
            
            # Handle list indexing (e.g., "drivers[0]")
            if "[" in part and "]" in part:
                field_name = part[:part.index("[")]
                index = int(part[part.index("[") + 1:part.index("]")])
                
                if hasattr(current, field_name):
                    current = getattr(current, field_name)
                elif isinstance(current, dict) and field_name in current:
                    current = current[field_name]
                else:
                    return None
                
                if isinstance(current, list) and len(current) > index:
                    current = current[index]
                else:
                    return None
            elif hasattr(current, part):
                current = getattr(current, part)
            elif isinstance(current, dict) and part in current:
                current = current[part]
            else:
                return None
        
        return current
    
    def create_error(
        self,
        rule_id: str,
        severity: ErrorSeverity,
        field_path: str,
        error_message: str,
        question_reference: Optional[str] = None,
        page_number: Optional[int] = None,
        insurance_context: Optional[str] = None,
        suggestion: Optional[str] = None,
        requires_supplemental: Optional[str] = None,
        is_red_flag: bool = False,
        actions: Optional[Dict[str, bool]] = None,
    ) -> ValidationErrorSchema:
        """
        Create a validation error with standard structure.
        
        Args:
            rule_id: Unique rule identifier
            severity: Error severity level
            field_path: Path to the problematic field
            error_message: Human-readable error message
            question_reference: Form question reference (e.g., "Q32")
            page_number: PDF page number (1-13)
            insurance_context: Why this matters for underwriting
            suggestion: How to fix the issue
            requires_supplemental: Required supplemental form ID
            is_red_flag: Critical underwriting concern
            actions: Available UI actions
            
        Returns:
            ValidationErrorSchema instance
        """
        default_actions = {
            "go_to_field": True,
            "add_explanation": False,
            "attach_document": False,
            "acknowledge": severity in [ErrorSeverity.WARNING, ErrorSeverity.INFO],
            "escalate": is_red_flag or severity == ErrorSeverity.CRITICAL,
        }
        
        if actions:
            default_actions.update(actions)
        
        return ValidationErrorSchema(
            rule_id=rule_id,
            severity=severity,
            field_path=field_path,
            question_reference=question_reference,
            page_number=page_number,
            error_message=error_message,
            insurance_context=insurance_context,
            suggestion=suggestion,
            requires_supplemental=requires_supplemental,
            is_red_flag=is_red_flag,
            actions=default_actions,
        )
    
    def is_empty(self, value: Any) -> bool:
        """Check if a value is empty/missing"""
        if value is None:
            return True
        if isinstance(value, str) and not value.strip():
            return True
        if isinstance(value, (list, dict)) and len(value) == 0:
            return True
        return False
