"""
Dynamic Rules Validator

Validates applications using natural language rules from rules.txt file.
Rules can be updated without code changes - just edit the file or use the API.
"""

import json
import logging
from typing import List, Dict, Any
from pathlib import Path
import httpx

from app.services.validation.validators.base import BaseValidator
from app.schemas.application import GarageApplicationSchema
from app.schemas.validation import ValidationErrorSchema
from app.schemas.common import ErrorSeverity
from app.config import settings

logger = logging.getLogger(__name__)

RULES_FILE = Path("rules.txt")


class DynamicRulesValidator(BaseValidator):
    """
    Validates applications using natural language rules interpreted by LLM.
    
    Rules are loaded from rules.txt and can be updated:
    - By editing rules.txt directly
    - Via API: POST /api/v1/rules/add
    - Via API: PUT /api/v1/rules/
    
    No code changes needed to add/modify rules!
    """
    
    def __init__(self):
        self.api_key = settings.OPENAI_API_KEY
        self.enabled = bool(self.api_key) and getattr(settings, 'USE_LLM_VALIDATION', False)
        self.rules = self._load_rules()
        logger.info(f"DynamicRulesValidator initialized: enabled={self.enabled}, rules_loaded={len(self.rules)} chars")
    
    def _load_rules(self) -> str:
        """Load rules from file, reload on each validation for live updates"""
        if RULES_FILE.exists():
            return RULES_FILE.read_text()
        else:
            logger.warning(f"Rules file not found: {RULES_FILE}")
            return ""
    
    async def validate(
        self,
        application: GarageApplicationSchema,
    ) -> List[ValidationErrorSchema]:
        """
        Validate application against dynamic natural language rules.
        """
        if not self.enabled:
            logger.debug("Dynamic rules validation disabled")
            return []
        
        # Reload rules from file (allows live updates without restart)
        self.rules = self._load_rules()
        
        if not self.rules:
            logger.warning("No rules loaded, skipping dynamic validation")
            return []
        
        # Convert application to dict
        try:
            app_data = application.model_dump(exclude_none=True)
        except:
            app_data = application.dict(exclude_none=True)
        
        prompt = self._build_prompt(app_data)
        
        try:
            logger.info("Running dynamic rules validation...")
            response = await self._call_openai(prompt)
            violations = self._parse_response(response)
            
            # Convert to ValidationErrorSchema
            errors = []
            for v in violations:
                severity_str = v.get("severity", "WARNING").upper()
                if severity_str == "ERROR":
                    severity = ErrorSeverity.ERROR
                elif severity_str == "CRITICAL":
                    severity = ErrorSeverity.CRITICAL
                elif severity_str == "INFO":
                    severity = ErrorSeverity.INFO
                else:
                    severity = ErrorSeverity.WARNING
                
                errors.append(self.create_error(
                    rule_id=f"DYNAMIC_RULE_{v.get('rule_number', 0)}",
                    severity=severity,
                    field_path=v.get("field_path", "general"),
                    error_message=v.get("message", "Rule violation detected"),
                    suggestion=v.get("suggestion"),
                    insurance_context=f"Rule: {v.get('rule_text', 'Dynamic rule')}",
                ))
            
            logger.info(f"Dynamic rules validation found {len(errors)} issues")
            return errors
            
        except Exception as e:
            logger.error(f"Dynamic rules validation failed: {e}")
            return []
    
    def _build_prompt(self, data: Dict[str, Any]) -> str:
        return f"""You are a validation engine for Garage Liability Insurance Applications.

## VALIDATION RULES TO APPLY:
{self.rules}

## APPLICATION DATA TO VALIDATE:
```json
{json.dumps(data, indent=2, default=str)[:7000]}
```

## YOUR TASK:
1. Check EACH numbered rule against the application data
2. Report ANY rule violations found
3. Be thorough and check every applicable rule
4. Skip rules that don't apply (e.g., state-specific rules for other states)

## IMPORTANT:
- Only report actual violations, not warnings about missing optional data
- If a rule says "required", severity is ERROR
- If a rule says "flag" or "review", severity is WARNING
- State-specific rules are INFO unless they say "required"

## RESPONSE FORMAT (JSON array only):
[
  {{
    "rule_number": 5,
    "rule_text": "If years in business is less than 3, an experience explanation is required",
    "severity": "ERROR",
    "field_path": "applicant.experience_explanation",
    "message": "Business has 1 year in operation but no experience explanation provided",
    "suggestion": "Add explanation of prior relevant experience in the designated field"
  }}
]

Return ONLY a valid JSON array. Return empty array [] if no violations found."""

    async def _call_openai(self, prompt: str) -> str:
        """Call OpenAI API"""
        async with httpx.AsyncClient(timeout=90.0) as client:
            response = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "gpt-4o-mini",
                    "messages": [
                        {
                            "role": "system",
                            "content": "You are a precise validation engine. Check each rule exactly as written. Return only valid JSON."
                        },
                        {"role": "user", "content": prompt}
                    ],
                    "temperature": 0.1,
                    "max_tokens": 2500,
                }
            )
            
            if response.status_code != 200:
                raise Exception(f"OpenAI API returned {response.status_code}: {response.text[:500]}")
            
            return response.json()["choices"][0]["message"]["content"]
    
    def _parse_response(self, response: str) -> List[Dict[str, Any]]:
        """Parse LLM response into list of violations"""
        try:
            response = response.strip()
            
            # Handle markdown code blocks
            if "```json" in response:
                response = response.split("```json")[1].split("```")[0]
            elif "```" in response:
                parts = response.split("```")
                if len(parts) >= 2:
                    response = parts[1]
            
            violations = json.loads(response)
            
            if isinstance(violations, list):
                return [v for v in violations if isinstance(v, dict) and v.get("message")]
            return []
            
        except json.JSONDecodeError as e:
            logger.warning(f"Could not parse LLM response: {e}")
            logger.debug(f"Response was: {response[:500]}")
            return []
