"""
State-Specific Validator - Layer 6

Validates state-specific requirements:
- Missouri: Do not answer Q8 (cancellation history)
- Certain states: Different distance thresholds for Q30
- State-specific fraud statements
"""

from typing import List, Set

from app.schemas.application import GarageApplicationSchema
from app.schemas.validation import ValidationErrorSchema
from app.schemas.common import ErrorSeverity
from app.services.validation.validators.base import BaseValidator


class StateSpecificValidator(BaseValidator):
    """
    Layer 6: State-Specific Validation
    
    Validates state regulations and requirements that vary by location.
    """
    
    # States with 50-mile threshold for Q30 (instead of 300)
    SHORT_DISTANCE_STATES: Set[str] = {"KS", "KY", "NH", "MD", "ME", "WV"}
    
    # Missouri: Skip Q8
    SKIP_Q8_STATES: Set[str] = {"MO"}
    
    # States requiring specific UM/UIM forms
    UM_UIM_FORM_STATES: Set[str] = {
        "AL", "AR", "CO", "CT", "DE", "FL", "GA", "IL", "IN", "KS",
        "KY", "LA", "MD", "ME", "MI", "MN", "MO", "MS", "MT", "NC",
        "ND", "NE", "NH", "NJ", "NM", "NV", "NY", "OH", "OK", "OR",
        "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VA", "VT", "WA",
        "WI", "WV", "WY"
    }
    
    # States with specific PIP requirements
    PIP_STATES: Set[str] = {
        "FL", "HI", "KS", "KY", "MA", "MI", "MN", "NJ", "NY", 
        "ND", "OR", "PA", "UT"
    }
    
    async def validate(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """Run all state-specific validations"""
        errors: List[ValidationErrorSchema] = []
        
        state = application.applicant.state
        if not state:
            return errors  # Can't validate without state
        
        state = state.upper()
        
        # Missouri: Q8 should be skipped
        errors.extend(self._check_missouri_q8(application, state))
        
        # Distance threshold for Q30
        errors.extend(self._check_distance_threshold(application, state))
        
        # UM/UIM form requirements
        errors.extend(self._check_um_uim_requirements(application, state))
        
        # PIP requirements
        errors.extend(self._check_pip_requirements(application, state))
        
        # Stop Gap coverage (monopolistic states)
        errors.extend(self._check_stop_gap(application, state))
        
        return errors
    
    def _check_missouri_q8(
        self,
        application: GarageApplicationSchema,
        state: str,
    ) -> List[ValidationErrorSchema]:
        """Missouri applicants should not answer Q8"""
        errors = []
        
        if state in self.SKIP_Q8_STATES:
            if application.insurance_history.has_been_cancelled is not None:
                errors.append(self.create_error(
                    rule_id="STATE_MO_Q8",
                    severity=ErrorSeverity.INFO,
                    field_path="insurance_history.has_been_cancelled",
                    question_reference="Q8",
                    page_number=3,
                    error_message=(
                        "Missouri applicants should NOT answer Q8 (cancellation history)"
                    ),
                    insurance_context=(
                        "Per Missouri state regulations, applicants are not required "
                        "to disclose prior cancellations, declinations, or non-renewals. "
                        "This question should be left blank for Missouri applicants."
                    ),
                    suggestion="Leave Q8 blank for Missouri applicants.",
                ))
        
        return errors
    
    def _check_distance_threshold(
        self,
        application: GarageApplicationSchema,
        state: str,
    ) -> List[ValidationErrorSchema]:
        """Check state-specific distance thresholds for Q30"""
        errors = []
        
        if state in self.SHORT_DISTANCE_STATES:
            longest_trip = application.sales_operations.longest_trip_miles
            long_distance = application.sales_operations.long_distance_trips
            
            # For these states, >50 miles is considered long distance
            if longest_trip and longest_trip > 50 and not long_distance:
                errors.append(self.create_error(
                    rule_id="STATE_DISTANCE_THRESHOLD",
                    severity=ErrorSeverity.WARNING,
                    field_path="sales_operations.long_distance_trips",
                    question_reference="Q30",
                    page_number=5,
                    error_message=(
                        f"In {state}, trips over 50 miles are considered 'long distance' "
                        f"(you indicated {longest_trip} miles)"
                    ),
                    insurance_context=(
                        f"For operations in {state}, the threshold for 'long distance' "
                        f"trips in Q30 is 50 miles, not 300 miles. Trips exceeding this "
                        f"distance require additional disclosure."
                    ),
                    suggestion=(
                        "Answer 'Yes' to Q30 and provide trip details since your "
                        f"longest trip ({longest_trip} miles) exceeds the {state} "
                        "threshold of 50 miles."
                    ),
                ))
        
        return errors
    
    def _check_um_uim_requirements(
        self,
        application: GarageApplicationSchema,
        state: str,
    ) -> List[ValidationErrorSchema]:
        """Check UM/UIM coverage requirements"""
        errors = []
        
        # Check if UM/UIM is requested or state requires selection
        has_um = application.coverage.uninsured_motorist is not None
        has_uim = application.coverage.underinsured_motorist is not None
        
        if state in self.UM_UIM_FORM_STATES:
            if not has_um and not has_uim:
                errors.append(self.create_error(
                    rule_id=f"STATE_UM_UIM_{state}",
                    severity=ErrorSeverity.INFO,
                    field_path="coverage.uninsured_motorist",
                    question_reference="Coverage",
                    page_number=10,
                    error_message=(
                        f"{state} requires signed form selecting or rejecting UM/UIM coverage"
                    ),
                    insurance_context=(
                        f"In {state}, a signed state form is required to select or reject "
                        f"Uninsured/Underinsured Motorist coverage. This form must be "
                        f"completed even if coverage is being rejected."
                    ),
                    suggestion=(
                        "Complete the state UM/UIM selection/rejection form and attach "
                        "to the application."
                    ),
                    actions={"attach_document": True},
                ))
        
        return errors
    
    def _check_pip_requirements(
        self,
        application: GarageApplicationSchema,
        state: str,
    ) -> List[ValidationErrorSchema]:
        """Check PIP (Personal Injury Protection) requirements"""
        errors = []
        
        if state in self.PIP_STATES:
            # For dealer operations in PIP states
            if application.sales_operations.has_dealer_license:
                errors.append(self.create_error(
                    rule_id=f"STATE_PIP_{state}",
                    severity=ErrorSeverity.INFO,
                    field_path="coverage",
                    question_reference="Coverage",
                    page_number=10,
                    error_message=(
                        f"{state} requires signed PIP selection/rejection form"
                    ),
                    insurance_context=(
                        f"{state} is a no-fault state with Personal Injury Protection "
                        f"requirements. A signed state form selecting or rejecting PIP "
                        f"coverage is required."
                    ),
                    suggestion=(
                        "Complete the state PIP selection/rejection form and attach "
                        "to the application."
                    ),
                    actions={"attach_document": True},
                ))
        
        return errors
    
    def _check_stop_gap(
        self,
        application: GarageApplicationSchema,
        state: str,
    ) -> List[ValidationErrorSchema]:
        """Check Stop Gap coverage for monopolistic states"""
        errors = []
        
        # Monopolistic workers comp states
        MONOPOLISTIC_STATES = {"ND", "OH", "WA", "WY"}
        
        if state in MONOPOLISTIC_STATES:
            # Check if Stop Gap is selected in optional coverages
            has_stop_gap = "stop_gap" in [
                c.lower().replace(" ", "_").replace("-", "_") 
                for c in (application.coverage.optional_coverages or [])
            ]
            
            if not has_stop_gap:
                errors.append(self.create_error(
                    rule_id=f"STATE_STOP_GAP_{state}",
                    severity=ErrorSeverity.INFO,
                    field_path="coverage.optional_coverages",
                    question_reference="Optional Coverages",
                    page_number=9,
                    error_message=(
                        f"Consider Stop Gap - Employers Liability Coverage for {state}"
                    ),
                    insurance_context=(
                        f"{state} is a monopolistic workers' compensation state. "
                        f"Stop Gap coverage provides Employers Liability protection "
                        f"that is not included in state workers' comp fund coverage."
                    ),
                    suggestion=(
                        f"Consider adding Stop Gap - Employers Liability Coverage "
                        f"(available for ND, OH, WA, and WY only)."
                    ),
                ))
        
        return errors
