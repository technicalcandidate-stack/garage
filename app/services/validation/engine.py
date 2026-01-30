"""
Validation Engine - Main Orchestrator

Coordinates all validation layers and produces comprehensive results.
"""

import logging
from datetime import datetime
from typing import List, Dict, Set
from uuid import uuid4

from app.schemas.application import GarageApplicationSchema
from app.schemas.validation import (
    ValidationResultSchema,
    ValidationErrorSchema,
    ValidationSummary,
)
from app.schemas.common import ErrorSeverity, ValidationStatus
from app.services.validation.validators.syntactic import SyntacticValidator
from app.services.validation.validators.semantic import SemanticValidator
from app.services.validation.validators.cross_field import CrossFieldValidator
from app.services.validation.validators.business_logic import BusinessLogicValidator
from app.services.validation.validators.red_flags import RedFlagValidator
from app.services.validation.validators.state_specific import StateSpecificValidator
from app.services.validation.validators.llm_validator import LLMValidator
from app.services.validation.validators.dynamic_rules_validator import DynamicRulesValidator
from app.services.validation.validators.anvil_schema_validator import AnvilSchemaValidator
from app.services.validation.validators.yaml_rules_validator import YAMLRulesValidator

logger = logging.getLogger(__name__)


class ValidationEngine:
    """
    Main validation engine that orchestrates all validation layers.
    
    Validation Layers (in order):
    1. Syntactic: Required fields, data types, formats
    2. Semantic: Business meaning, conventions
    3. Cross-Field: Field interdependencies
    4. Business Logic: Insurance domain rules
    5. Red Flags: Critical underwriting concerns
    6. State-Specific: State regulations
    """
    
    VERSION = "1.0.0"
    
    def __init__(self):
        """Initialize all validators"""
        self.validators = [
            YAMLRulesValidator(),    # YAML-based deterministic rules (edit validation_rules.yaml)
            AnvilSchemaValidator(),  # Schema-driven validation from Anvil form schema
            SyntacticValidator(),
            SemanticValidator(),
            CrossFieldValidator(),
            BusinessLogicValidator(),
            RedFlagValidator(),
            StateSpecificValidator(),
            LLMValidator(),          # AI-powered nuanced validation
            DynamicRulesValidator(), # Natural language rules (edit rules.txt)
        ]
        
        # Field path to section mapping for grouping errors
        self.section_mappings = {
            "applicant": "Applicant Information",
            "underwriting": "General Underwriting",
            "drivers": "Drivers & Employees",
            "locations": "Premises Information",
            "insurance_history": "Prior Insurance & Loss History",
            "risk_factors": "Related Operations & Risk Factors",
            "sales_operations": "Sales Questions",
            "service_operations": "Service Questions",
            "coverage": "Coverage Requested",
        }
    
    async def validate(
        self,
        application: GarageApplicationSchema,
        application_id: str = None,
    ) -> ValidationResultSchema:
        """
        Run comprehensive validation on an application.
        
        Args:
            application: The garage application data to validate
            application_id: Optional application ID
            
        Returns:
            Complete validation result with all errors categorized
        """
        logger.info(f"Starting validation for application {application_id or 'new'}")
        
        all_errors: List[ValidationErrorSchema] = []
        
        # Run all validators
        for validator in self.validators:
            try:
                validator_name = validator.__class__.__name__
                logger.debug(f"Running {validator_name}")
                
                errors = await validator.validate(application)
                all_errors.extend(errors)
                
                logger.debug(f"{validator_name} found {len(errors)} issues")
            except Exception as e:
                logger.error(f"Validator {validator.__class__.__name__} failed: {e}")
                # Add error for validator failure
                all_errors.append(ValidationErrorSchema(
                    rule_id=f"ENGINE_ERROR_{validator.__class__.__name__.upper()}",
                    severity=ErrorSeverity.WARNING,
                    field_path="__system__",
                    error_message=f"Validation layer '{validator.__class__.__name__}' encountered an error",
                    suggestion="Please contact support if this persists.",
                    actions={"escalate": True},
                ))
        
        # Compile results
        result = self._compile_results(
            application_id=application_id or str(uuid4()),
            errors=all_errors,
        )
        
        logger.info(
            f"Validation complete: status={result.overall_status}, "
            f"critical={result.summary.critical_count}, "
            f"errors={result.summary.error_count}, "
            f"warnings={result.summary.warning_count}"
        )
        
        return result
    
    def _compile_results(
        self,
        application_id: str,
        errors: List[ValidationErrorSchema],
    ) -> ValidationResultSchema:
        """Compile validation errors into structured result"""
        
        # Initialize counters
        critical_count = 0
        error_count = 0
        warning_count = 0
        info_count = 0
        
        # Group errors by severity
        errors_by_severity: Dict[str, List[ValidationErrorSchema]] = {
            "critical": [],
            "errors": [],
            "warnings": [],
            "info": [],
        }
        
        # Group errors by section
        errors_by_section: Dict[str, List[ValidationErrorSchema]] = {}
        
        # Red flags
        red_flags: List[ValidationErrorSchema] = []
        
        # Required supplementals
        required_supplementals: Set[str] = set()
        
        for error in errors:
            # Count by severity
            if error.severity == ErrorSeverity.CRITICAL:
                critical_count += 1
                errors_by_severity["critical"].append(error)
            elif error.severity == ErrorSeverity.ERROR:
                error_count += 1
                errors_by_severity["errors"].append(error)
            elif error.severity == ErrorSeverity.WARNING:
                warning_count += 1
                errors_by_severity["warnings"].append(error)
            else:
                info_count += 1
                errors_by_severity["info"].append(error)
            
            # Group by section
            section = self._get_section_from_path(error.field_path)
            if section not in errors_by_section:
                errors_by_section[section] = []
            errors_by_section[section].append(error)
            
            # Collect red flags
            if error.is_red_flag:
                red_flags.append(error)
            
            # Collect supplementals
            if error.requires_supplemental:
                required_supplementals.add(error.requires_supplemental)
        
        # Determine overall status
        if critical_count > 0:
            overall_status = ValidationStatus.CRITICAL
        elif error_count > 0:
            overall_status = ValidationStatus.ERRORS
        elif warning_count > 0:
            overall_status = ValidationStatus.WARNINGS
        else:
            overall_status = ValidationStatus.VALID
        
        # Create summary
        summary = ValidationSummary(
            critical_count=critical_count,
            error_count=error_count,
            warning_count=warning_count,
            info_count=info_count,
            total_fields=0,  # Would need schema inspection
            validated_fields=0,
            missing_fields=self._count_missing_fields(errors),
            invalid_fields=self._count_invalid_fields(errors),
        )
        
        # Build result
        return ValidationResultSchema(
            id=None,
            application_id=application_id,
            validated_at=datetime.utcnow(),
            overall_status=overall_status,
            submission_ready=critical_count == 0 and error_count == 0,
            summary=summary,
            errors=errors_by_severity,
            errors_by_section=errors_by_section,
            required_supplementals=list(required_supplementals),
            red_flags=red_flags,
        )
    
    def _get_section_from_path(self, field_path: str) -> str:
        """Map field path to section name"""
        if not field_path or field_path == "__system__":
            return "System"
        
        root = field_path.split(".")[0].split("[")[0]
        return self.section_mappings.get(root, "Other")
    
    def _count_missing_fields(
        self,
        errors: List[ValidationErrorSchema],
    ) -> int:
        """Count errors that are missing/required field errors"""
        return sum(
            1 for e in errors
            if e.rule_id.startswith("REQ_") and e.severity in [ErrorSeverity.ERROR, ErrorSeverity.CRITICAL]
        )
    
    def _count_invalid_fields(
        self,
        errors: List[ValidationErrorSchema],
    ) -> int:
        """Count errors that are format/validation errors"""
        return sum(
            1 for e in errors
            if e.rule_id.startswith("FORMAT_") or e.rule_id.startswith("SEM_")
        )


# Singleton instance
validation_engine = ValidationEngine()
