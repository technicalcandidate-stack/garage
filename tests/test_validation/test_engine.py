"""
Tests for the validation engine.
"""

import pytest
from app.services.validation.engine import ValidationEngine
from app.schemas.common import ValidationStatus, ErrorSeverity


@pytest.fixture
def engine():
    return ValidationEngine()


@pytest.mark.asyncio
async def test_valid_application_passes(engine, valid_application):
    """Test that a valid application passes validation"""
    result = await engine.validate(valid_application)
    
    # May have warnings/info but should not have critical errors
    assert result.summary.critical_count == 0
    # The application we created should have minimal errors
    

@pytest.mark.asyncio
async def test_minimal_application_has_errors(engine, minimal_application):
    """Test that a minimal application has required field errors"""
    result = await engine.validate(minimal_application)
    
    # Should have many errors for missing required fields
    assert result.summary.error_count > 0
    assert result.overall_status in [ValidationStatus.ERRORS, ValidationStatus.CRITICAL]
    assert result.submission_ready == False
    
    # Check that we have required field errors
    error_rule_ids = [e.rule_id for e in result.errors.get("errors", [])]
    assert any("REQ_" in rule_id for rule_id in error_rule_ids)


@pytest.mark.asyncio
async def test_red_flag_detection(engine, red_flag_application):
    """Test that red flags are detected"""
    result = await engine.validate(red_flag_application)
    
    # Should have critical errors from red flags
    assert result.summary.critical_count >= 1
    assert result.overall_status == ValidationStatus.CRITICAL
    
    # Check red flags list
    assert len(result.red_flags) >= 1
    
    # Plate loaning should be detected
    red_flag_rules = [rf.rule_id for rf in result.red_flags]
    assert "RF_PLATE_LOANING" in red_flag_rules or any("PLATE" in r for r in red_flag_rules)


@pytest.mark.asyncio
async def test_validation_groups_errors_by_section(engine, minimal_application):
    """Test that errors are properly grouped by section"""
    result = await engine.validate(minimal_application)
    
    # Should have errors grouped by section
    assert len(result.errors_by_section) > 0
    
    # Applicant section should have errors
    assert "Applicant Information" in result.errors_by_section


@pytest.mark.asyncio
async def test_validation_returns_submission_ready(engine, valid_application):
    """Test that submission_ready is calculated correctly"""
    result = await engine.validate(valid_application)
    
    # submission_ready should be True only when no critical/errors
    expected_ready = result.summary.critical_count == 0 and result.summary.error_count == 0
    assert result.submission_ready == expected_ready
