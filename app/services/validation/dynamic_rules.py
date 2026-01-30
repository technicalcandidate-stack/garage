"""
Dynamic Rules Engine - Natural Language Rules

Allows validation rules to be defined in plain English and stored in database/file.
LLM interprets and applies these rules at runtime.
"""

import json
import logging
from typing import List, Dict, Any, Optional
from pathlib import Path
import httpx

from app.config import settings

logger = logging.getLogger(__name__)

# Default rules in natural language
DEFAULT_RULES = """
# Garage Liability Application Validation Rules

## Required Fields
1. Business name is required
2. Mailing address is required
3. At least one garage operation location is required (or mark as 100% Mobile)
4. Liability coverage limit per accident is required

## Business Logic Rules
5. If years in business is less than 3, an experience explanation is required
6. Policy end date must be after policy start date
7. If not a new venture, prior carrier information is required
8. Either "No Known Losses" must be checked OR loss details must be provided

## State-Specific Rules
9. Florida (FL) requires PIP coverage selection
10. Kentucky (KY) requires signed UM/UIM selection form

## Risk Flags (Warnings)
11. If salvage operations exceed 25%, flag for underwriter review
12. If more than 3 losses in past 3 years, flag as high risk
13. If business description mentions towing but towing percentage is 0%, flag inconsistency

## Data Quality Rules
14. Phone number must be 10 digits
15. Zip code must be 5 digits
16. State must be valid 2-letter abbreviation
17. Dates must be in valid format
"""


class DynamicRulesEngine:
    """
    Validates applications using natural language rules interpreted by LLM.
    
    Rules can be:
    - Loaded from a text file
    - Stored in database
    - Modified without code changes
    """
    
    def __init__(self, rules_file: Optional[Path] = None):
        self.api_key = settings.OPENAI_API_KEY
        self.enabled = bool(self.api_key)
        
        # Load rules from file or use defaults
        if rules_file and rules_file.exists():
            self.rules = rules_file.read_text()
            logger.info(f"Loaded rules from {rules_file}")
        else:
            self.rules = DEFAULT_RULES
            logger.info("Using default validation rules")
    
    def update_rules(self, new_rules: str) -> None:
        """Update rules at runtime without restart"""
        self.rules = new_rules
        logger.info("Validation rules updated")
    
    def add_rule(self, rule: str) -> None:
        """Add a new rule to existing rules"""
        self.rules += f"\n{len(self.rules.split(chr(10)))}. {rule}"
        logger.info(f"Added new rule: {rule}")
    
    async def validate(self, extracted_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Validate extracted data against natural language rules.
        
        The LLM reads both the rules and the data, then returns violations.
        """
        if not self.enabled:
            logger.warning("Dynamic rules engine disabled (no API key)")
            return []
        
        prompt = self._build_prompt(extracted_data)
        
        try:
            response = await self._call_llm(prompt)
            return self._parse_response(response)
        except Exception as e:
            logger.error(f"Dynamic rules validation failed: {e}")
            return []
    
    def _build_prompt(self, data: Dict[str, Any]) -> str:
        return f"""You are a validation engine for insurance applications.

## VALIDATION RULES (Apply these exactly):
{self.rules}

## APPLICATION DATA TO VALIDATE:
```json
{json.dumps(data, indent=2, default=str)[:6000]}
```

## YOUR TASK:
1. Check EACH rule against the application data
2. Report ANY violations found
3. Be thorough - check every applicable rule

## RESPONSE FORMAT (JSON array):
[
  {{
    "rule_number": 5,
    "rule_text": "If years in business is less than 3, an experience explanation is required",
    "severity": "ERROR",
    "field_path": "applicant.experience_explanation",
    "message": "Business has 1 year in operation but no experience explanation provided",
    "suggestion": "Add explanation of prior relevant experience"
  }}
]

Rules about severity:
- "Required" rules = ERROR
- "Flag" or "Warning" rules = WARNING
- State-specific = INFO (unless required)

Return ONLY valid JSON. Empty array [] if no violations."""

    async def _call_llm(self, prompt: str) -> str:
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
                            "content": "You are a precise validation engine. Check rules exactly as written. Return only JSON."
                        },
                        {"role": "user", "content": prompt}
                    ],
                    "temperature": 0.1,
                    "max_tokens": 2000,
                }
            )
            
            if response.status_code != 200:
                raise Exception(f"OpenAI API returned {response.status_code}: {response.text}")
            
            return response.json()["choices"][0]["message"]["content"]
    
    def _parse_response(self, response: str) -> List[Dict[str, Any]]:
        """Parse LLM response into list of violations"""
        try:
            response = response.strip()
            if "```json" in response:
                response = response.split("```json")[1].split("```")[0]
            elif "```" in response:
                response = response.split("```")[1].split("```")[0]
            
            violations = json.loads(response)
            return violations if isinstance(violations, list) else []
        except json.JSONDecodeError:
            logger.warning(f"Could not parse LLM response: {response[:200]}")
            return []


# API endpoint to update rules (would be added to FastAPI routes)
"""
Example API usage:

POST /api/v1/rules/update
{
    "rules": "1. Business name is required\\n2. New custom rule here..."
}

POST /api/v1/rules/add
{
    "rule": "If gross receipts exceed $1M, require additional documentation"
}

GET /api/v1/rules
Returns current rules text
"""
