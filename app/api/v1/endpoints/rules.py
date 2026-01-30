"""
Rules Management API

Endpoints to view and update validation rules without code changes.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from pathlib import Path
from typing import Optional

router = APIRouter()

RULES_FILE = Path("rules.txt")


class RulesUpdate(BaseModel):
    rules: str


class RuleAdd(BaseModel):
    rule: str


class RulesResponse(BaseModel):
    rules: str
    rule_count: int


@router.get("/", response_model=RulesResponse)
async def get_rules():
    """Get current validation rules"""
    if RULES_FILE.exists():
        rules_text = RULES_FILE.read_text()
    else:
        rules_text = "No rules file found"
    
    # Count actual rules (lines starting with numbers)
    rule_count = len([
        line for line in rules_text.split("\n") 
        if line.strip() and line.strip()[0].isdigit()
    ])
    
    return RulesResponse(rules=rules_text, rule_count=rule_count)


@router.put("/", response_model=RulesResponse)
async def update_rules(update: RulesUpdate):
    """
    Replace all validation rules.
    
    Rules should be in natural language, one per line, numbered.
    Example:
        1. Business name is required
        2. If years in business < 3, require experience explanation
    """
    RULES_FILE.write_text(update.rules)
    
    rule_count = len([
        line for line in update.rules.split("\n") 
        if line.strip() and line.strip()[0].isdigit()
    ])
    
    return RulesResponse(rules=update.rules, rule_count=rule_count)


@router.post("/add")
async def add_rule(rule: RuleAdd):
    """Add a single new rule to existing rules"""
    if RULES_FILE.exists():
        current_rules = RULES_FILE.read_text()
    else:
        current_rules = "# Validation Rules\n"
    
    # Find the highest rule number
    lines = current_rules.split("\n")
    max_num = 0
    for line in lines:
        line = line.strip()
        if line and line[0].isdigit():
            try:
                num = int(line.split(".")[0])
                max_num = max(max_num, num)
            except:
                pass
    
    # Add new rule with next number
    new_rule_line = f"\n{max_num + 1}. {rule.rule}"
    updated_rules = current_rules + new_rule_line
    
    RULES_FILE.write_text(updated_rules)
    
    return {
        "message": f"Rule added as #{max_num + 1}",
        "rule": rule.rule,
        "total_rules": max_num + 1
    }


@router.delete("/{rule_number}")
async def delete_rule(rule_number: int):
    """Delete a rule by number"""
    if not RULES_FILE.exists():
        raise HTTPException(status_code=404, detail="Rules file not found")
    
    current_rules = RULES_FILE.read_text()
    lines = current_rules.split("\n")
    
    # Remove the rule with matching number
    new_lines = []
    deleted = False
    for line in lines:
        stripped = line.strip()
        if stripped and stripped[0].isdigit():
            try:
                num = int(stripped.split(".")[0])
                if num == rule_number:
                    deleted = True
                    continue
            except:
                pass
        new_lines.append(line)
    
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Rule #{rule_number} not found")
    
    RULES_FILE.write_text("\n".join(new_lines))
    
    return {"message": f"Rule #{rule_number} deleted"}
