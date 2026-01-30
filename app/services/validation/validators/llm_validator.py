"""
LLM-based validation for nuanced checks that hardcoded rules can't handle.

This validator uses GPT-4 to catch issues that require human-like judgment:
- Business description vs operations mismatch
- Suspicious patterns in loss history
- Reasonableness of gross receipts for business type
- Experience/years in business inconsistencies
"""

import json
import logging
from typing import List, Dict, Any
import httpx

from app.services.validation.validators.base import BaseValidator
from app.schemas.application import GarageApplicationSchema
from app.schemas.validation import ValidationErrorSchema
from app.schemas.common import ErrorSeverity
from app.config import settings

logger = logging.getLogger(__name__)


class LLMValidator(BaseValidator):
    """
    Uses LLM (GPT-4) to validate extracted application data for nuanced issues
    that hardcoded rules might miss.
    
    This handles the "can't handle nuanced cases" limitation of rule-based validation.
    """
    
    def __init__(self):
        self.api_key = settings.OPENAI_API_KEY
        self.enabled = bool(self.api_key) and getattr(settings, 'USE_LLM_VALIDATION', False)
        logger.info(f"LLMValidator initialized: enabled={self.enabled}")
        
    async def validate(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """
        Validate application using LLM for nuanced checks.
        
        Args:
            application: The garage application to validate
            
        Returns:
            List of validation errors found by LLM
        """
        if not self.enabled:
            logger.debug("LLM validation disabled")
            return []
        
        # Convert application to dict for LLM
        app_data = self._application_to_dict(application)
        
        prompt = self._build_validation_prompt(app_data)
        
        try:
            logger.info("Running LLM validation...")
            response = await self._call_openai(prompt)
            issues = self._parse_response(response)
            
            # Convert LLM issues to ValidationErrorSchema
            errors = []
            for issue in issues:
                severity = ErrorSeverity.WARNING if issue.get("severity") == "WARNING" else ErrorSeverity.INFO
                
                errors.append(self.create_error(
                    rule_id=f"LLM_{issue.get('field_path', 'general').upper().replace('.', '_')}",
                    severity=severity,
                    field_path=issue.get("field_path", "general"),
                    error_message=issue.get("message", "LLM detected an issue"),
                    suggestion=issue.get("suggestion"),
                    insurance_context="Identified by AI-assisted review for nuanced business logic.",
                ))
            
            logger.info(f"LLM validation found {len(errors)} issues")
            return errors
            
        except Exception as e:
            logger.error(f"LLM validation failed: {e}")
            return []
    
    def _application_to_dict(self, application: GarageApplicationSchema) -> Dict[str, Any]:
        """Convert Pydantic model to dict, handling nested objects"""
        try:
            return application.model_dump(exclude_none=True)
        except:
            # Fallback for older Pydantic
            return application.dict(exclude_none=True)
    
    def _build_validation_prompt(self, data: Dict[str, Any]) -> str:
        return f"""You are an expert insurance underwriter reviewing a Garage Liability Application.

## Extracted Application Data:
```json
{json.dumps(data, indent=2, default=str)[:8000]}
```

## Your Task:
Review this application for NUANCED issues that simple rule-based checks would miss. Focus on:

### 1. Inconsistencies & Mismatches
- Does the business description match the declared operations percentages?
- Do driver ages/DOBs make sense for their claimed experience levels?
- Are gross receipts reasonable for the business type and size?
- Does employee count match the business scale?

### 2. Red Flags & Suspicious Patterns
- Unusually high loss history relative to business size
- Significant mismatch between years in business and years of experience
- Business description that suggests higher risk than declared

### 3. Missing Context That Needs Clarification
- New business (0 years) with significant experience - needs explanation
- High-risk operations without adequate coverage
- Unusual business combinations

### 4. Reasonableness Checks
- Are liability limits appropriate for the gross receipts?
- Does the number of drivers match the business scale?
- Are the operation percentages realistic?

## Response Rules:
1. Only report NUANCED issues - don't repeat simple checks like "field is missing"
2. Focus on issues that require BUSINESS JUDGMENT
3. Be specific about WHY something is concerning
4. Return EMPTY ARRAY [] if no nuanced issues found

## Response Format (JSON only):
[
  {{
    "severity": "WARNING",
    "field_path": "applicant.years_in_operation",
    "message": "Business has 0 years in operation but owner claims 20 years experience - clarification needed on whether this is a new entity with experienced ownership",
    "suggestion": "Request explanation of prior experience or verify years in operation"
  }}
]

Return ONLY valid JSON array. No explanation text before or after."""

    async def _call_openai(self, prompt: str) -> str:
        """Call OpenAI API"""
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "gpt-4o-mini",  # Fast and cheap, good for validation
                    "messages": [
                        {
                            "role": "system",
                            "content": "You are an expert insurance underwriter. Respond only with valid JSON arrays."
                        },
                        {
                            "role": "user", 
                            "content": prompt
                        }
                    ],
                    "temperature": 0.1,  # Low temperature for consistent, factual responses
                    "max_tokens": 1500,
                }
            )
            
            if response.status_code != 200:
                logger.error(f"OpenAI API error: {response.status_code} - {response.text}")
                raise Exception(f"OpenAI API returned {response.status_code}")
            
            result = response.json()
            return result["choices"][0]["message"]["content"]
    
    def _parse_response(self, response: str) -> List[Dict[str, Any]]:
        """Parse LLM response into list of issues"""
        try:
            response = response.strip()
            
            # Handle markdown code blocks
            if "```json" in response:
                response = response.split("```json")[1].split("```")[0]
            elif "```" in response:
                parts = response.split("```")
                if len(parts) >= 2:
                    response = parts[1]
            
            issues = json.loads(response)
            
            if isinstance(issues, list):
                # Filter out any invalid issues
                valid_issues = []
                for issue in issues:
                    if isinstance(issue, dict) and issue.get("message"):
                        valid_issues.append(issue)
                return valid_issues
            
            return []
            
        except json.JSONDecodeError as e:
            logger.warning(f"Could not parse LLM response as JSON: {e}")
            logger.debug(f"Response was: {response[:500]}")
            return []
