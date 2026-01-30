"""
Validation API Endpoints

Provides endpoints for validating garage applications.
"""

import logging
from typing import Optional, Any, Dict, List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.application import GarageApplicationSchema
from app.schemas.validation import (
    ValidationResultSchema,
    ValidateRequest,
    AcknowledgeErrorRequest,
    AcknowledgeErrorResponse,
    ValidationErrorSchema,
    ValidationSummary,
)
from app.schemas.common import ErrorSeverity, ValidationStatus
from app.services.validation.engine import validation_engine

logger = logging.getLogger(__name__)

router = APIRouter()


def clean_extracted_data(data: Dict[str, Any]) -> Dict[str, Any]:
    """Clean extracted data to handle common extraction issues"""
    if not data:
        return data
    
    # Clean drivers list - filter out obvious garbage entries
    if 'drivers' in data and isinstance(data['drivers'], list):
        cleaned_drivers = []
        seen_names = set()
        
        for driver in data['drivers']:
            if not isinstance(driver, dict):
                continue
            
            name = driver.get('name', '')
            
            # Skip entries that look like garbage (page markers, form labels, etc.)
            garbage_patterns = ['Page', 'Legal', 'Loss', 'Yes', 'No', 'Optional', 
                               'Aggregate', 'Dealers', 'Commercial', 'Medical',
                               'Broadened', 'Auto', 'Contractors', 'Cleaning',
                               'road', 'miles', 'for', 'Buy', 'sutie', 'Powers']
            
            if any(name == pattern for pattern in garbage_patterns):
                continue
            
            # Skip duplicate names
            if name in seen_names:
                continue
            seen_names.add(name)
            
            # Clean location_number - cap at 4
            if 'location_number' in driver:
                loc = driver.get('location_number')
                if isinstance(loc, int) and loc > 4:
                    driver['location_number'] = None
            
            # Clean status_code - cap at 10  
            if 'status_code' in driver:
                sc = driver.get('status_code')
                if isinstance(sc, int) and (sc > 10 or sc < 1):
                    driver['status_code'] = None
            
            cleaned_drivers.append(driver)
        
        data['drivers'] = cleaned_drivers
    
    return data


def create_error_response(parse_errors: List[Dict]) -> ValidationResultSchema:
    """Create a validation result from parsing errors"""
    from datetime import datetime
    
    errors = []
    
    for err in parse_errors[:10]:  # Limit to first 10 errors
        loc = err.get('loc', [])
        field_path = '.'.join(str(l) for l in loc)
        
        errors.append(ValidationErrorSchema(
            rule_id="SCHEMA_VALIDATION",
            severity=ErrorSeverity.ERROR,
            field_path=field_path,
            error_message=f"Data format issue: {err.get('msg', 'Invalid value')}",
            insurance_context="The extracted data has formatting issues that need correction.",
            suggestion="Please verify the PDF extraction or manually correct the data.",
        ))
    
    return ValidationResultSchema(
        application_id="extraction-validation",
        validated_at=datetime.utcnow(),
        overall_status=ValidationStatus.ERRORS,
        submission_ready=False,
        summary=ValidationSummary(
            critical_count=0,
            error_count=len(errors),
            warning_count=0,
            info_count=0,
        ),
        errors={
            "critical": [],
            "errors": errors,
            "warnings": [],
            "info": [],
        },
        errors_by_section={},
        red_flags=[],
        required_supplementals=[],
    )


@router.post(
    "/validate",
    response_model=ValidationResultSchema,
    summary="Validate an application",
    description="""
Validate a garage application and return comprehensive validation results.

## Validation Layers

The validation engine runs multiple layers of validation:

1. **Syntactic Validation**: Checks required fields, data types, and formats
2. **Semantic Validation**: Validates business meaning (LLC naming, license states)
3. **Cross-Field Validation**: Checks field interdependencies (operations totals)
4. **Business Logic Validation**: Insurance-specific rules (hobbyist, plate ratios)
5. **Red Flag Detection**: Critical underwriting concerns (plate loaning, extended test drives)
6. **State-Specific Validation**: State regulations (Missouri Q8, distance thresholds)

## Response Structure

The response includes:
- `overall_status`: VALID, WARNINGS, ERRORS, or CRITICAL
- `submission_ready`: Boolean indicating if application can be submitted
- `summary`: Counts of each error severity
- `errors`: Errors grouped by severity
- `errors_by_section`: Errors grouped by form section
- `red_flags`: Critical underwriting concerns
- `required_supplementals`: List of required supplemental forms
    """,
)
async def validate_application(
    request: ValidateRequest,
    db: AsyncSession = Depends(get_db),
) -> ValidationResultSchema:
    """
    Validate a garage application.
    
    Either provide:
    - `application_id`: ID of existing application in database
    - `application_data`: Raw application data to validate
    """
    try:
        # Get or construct application data
        if request.application_id:
            # TODO: Fetch from database
            # For now, require application_data
            raise HTTPException(
                status_code=status.HTTP_501_NOT_IMPLEMENTED,
                detail="Database lookup not yet implemented. Provide application_data.",
            )
        
        if not request.application_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Either application_id or application_data is required",
            )
        
        # Clean extracted data to handle common issues
        cleaned_data = clean_extracted_data(request.application_data)
        
        # Parse application data
        try:
            application = GarageApplicationSchema(**cleaned_data)
        except ValidationError as ve:
            logger.warning(f"Schema validation errors: {ve.error_count()} errors")
            # Return validation errors in a user-friendly format
            return create_error_response(ve.errors())
        except Exception as e:
            logger.error(f"Failed to parse application data: {e}")
            return create_error_response([{
                'loc': ['application_data'],
                'msg': str(e),
                'type': 'parse_error'
            }])
        
        # Run validation
        result = await validation_engine.validate(
            application=application,
            application_id=request.application_id,
        )
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Validation failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Validation failed: {str(e)}",
        )


@router.get(
    "/{application_id}/results",
    response_model=ValidationResultSchema,
    summary="Get validation results",
    description="Retrieve the latest validation results for an application.",
)
async def get_validation_results(
    application_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> ValidationResultSchema:
    """Get validation results for an application"""
    # TODO: Implement database lookup
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Not yet implemented",
    )


@router.post(
    "/acknowledge",
    response_model=AcknowledgeErrorResponse,
    summary="Acknowledge validation warnings",
    description="""
Acknowledge validation warnings to proceed with submission.

Only warnings and info-level issues can be acknowledged.
Critical errors and errors must be resolved before submission.
    """,
)
async def acknowledge_errors(
    request: AcknowledgeErrorRequest,
    db: AsyncSession = Depends(get_db),
) -> AcknowledgeErrorResponse:
    """Acknowledge validation warnings"""
    # TODO: Implement acknowledgment storage
    return AcknowledgeErrorResponse(
        acknowledged_count=len(request.error_rule_ids),
        status="success",
    )


@router.get(
    "/summary",
    summary="Get validation summary statistics",
    description="Get aggregate validation statistics across all applications.",
)
async def get_validation_summary(
    db: AsyncSession = Depends(get_db),
):
    """Get validation summary statistics"""
    return {
        "total_validations": 0,
        "pass_rate": 0.0,
        "common_errors": [],
        "red_flag_frequency": {},
    }
