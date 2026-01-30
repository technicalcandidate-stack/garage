"""
PDF Schema Extraction Endpoint

Upload a PDF and get the deterministic field schema for mapping configuration.
"""

import logging
from typing import Dict, Any, List
from fastapi import APIRouter, UploadFile, File, HTTPException, status
import fitz  # PyMuPDF

logger = logging.getLogger(__name__)

router = APIRouter()


def extract_fields_from_pdf(pdf_bytes: bytes) -> List[Dict[str, Any]]:
    """Extract all form fields from a PDF."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    fields = []
    
    for page_num, page in enumerate(doc):
        for widget in page.widgets():
            normalized = widget.field_name.lower()
            normalized = normalized.replace(" ", "").replace("-", "").replace("_", "")
            
            field = {
                "name": widget.field_name,
                "normalized": normalized,
                "type": widget.field_type_string,
                "value": widget.field_value,
                "page": page_num + 1,
                "position": {
                    "x": round(widget.rect.x0, 1),
                    "y": round(widget.rect.y0, 1),
                },
            }
            fields.append(field)
    
    doc.close()
    
    # Sort by page, then position
    fields.sort(key=lambda f: (f["page"], f["position"]["y"], f["position"]["x"]))
    
    return fields


def infer_mapping(field: dict) -> str:
    """Infer the most likely schema path for a field."""
    normalized = field["normalized"]
    field_type = field["type"]
    page = field["page"]
    
    # Common mappings for Colony Garage Application
    TEXT_MAPPINGS = {
        "text1": "applicant.policy_period_from",
        "text2": "applicant.policy_period_to",
        "text3": "applicant.business_trade_name",
        "text4": "applicant.business_entity_type_other",
        "text5": "applicant.mailing_address",
        "text6": "applicant.city",
        "text7": "applicant.county",
        "text8": "applicant.state",
        "text9": "applicant.zip_code",
        "text10": "applicant.phone",
        "text11": "applicant.website",
        "text12": "applicant.inspection_contact",
        "text13": "applicant.years_in_operation",
        "text14": "applicant.years_experience",
        "text15": "applicant.experience_explanation",
        "text16": "applicant.description_of_ops",
        "text17": "underwriting.gross_receipts_service",
        "text18": "underwriting.gross_receipts_sales",
        "text53": "drivers.0.location_number",
        "text54": "drivers.0.name",
        "text55": "drivers.0.date_of_birth",
        "text56": "drivers.0.driver_license_number",
        "text57": "drivers.0.license_state",
    }
    
    CHECKBOX_MAPPINGS = {
        "checkbox7": "applicant.business_entity_type=LLC",
        "checkbox164": "insurance_history.no_known_losses",
        "checkbox165": "insurance_history.is_new_venture",
        "checkbox168": "insurance_history.no_prior_insurance",
        "checkbox171": "locations.0.same_as_mailing",
        "checkbox188": "locations.0.security_type=None",
        "checkbox189": "locations.0.security_type=Fence & Gate",
        "checkbox190": "locations.0.security_type=Post & Cable",
        "checkbox191": "locations.0.security_type=In Building",
        "checkbox192": "locations.0.security_type=Other",
    }
    
    if field_type == "Text":
        return TEXT_MAPPINGS.get(normalized, "")
    elif field_type == "CheckBox":
        return CHECKBOX_MAPPINGS.get(normalized, "")
    
    return ""


@router.post(
    "/extract-schema",
    summary="Extract PDF field schema",
    description="""
Upload a PDF form and get the deterministic field schema.

This endpoint analyzes the PDF's form fields and returns:
- All field names (original and normalized)
- Field types (Text, CheckBox, etc.)
- Current values in the fields
- Suggested schema mappings

Use this to understand your PDF structure and configure field mappings.
    """,
)
async def extract_pdf_schema(
    file: UploadFile = File(..., description="PDF file to analyze"),
) -> Dict[str, Any]:
    """Extract the field schema from a PDF form."""
    
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files are accepted",
        )
    
    contents = await file.read()
    
    try:
        fields = extract_fields_from_pdf(contents)
    except Exception as e:
        logger.error(f"Failed to extract fields: {e}")
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Failed to parse PDF: {str(e)}",
        )
    
    # Count by type
    type_counts = {}
    for f in fields:
        t = f["type"]
        type_counts[t] = type_counts.get(t, 0) + 1
    
    # Add suggested mappings and group by page
    fields_with_mappings = []
    fields_by_page = {}
    
    for f in fields:
        f["suggested_mapping"] = infer_mapping(f)
        fields_with_mappings.append(f)
        
        page = f["page"]
        if page not in fields_by_page:
            fields_by_page[page] = []
        fields_by_page[page].append(f)
    
    # Generate mapping code
    mapping_lines = ["# Auto-generated field mappings", "COLONY_FORM_MAPPINGS = {"]
    for f in fields:
        if f["suggested_mapping"]:
            mapping_lines.append(f'    "{f["normalized"]}": "{f["suggested_mapping"]}",')
        else:
            mapping_lines.append(f'    # "{f["normalized"]}": "TODO",  # {f["name"]} [{f["type"]}]')
    mapping_lines.append("}")
    
    return {
        "filename": file.filename,
        "total_fields": len(fields),
        "type_counts": type_counts,
        "fields": fields_with_mappings,
        "fields_by_page": {str(k): v for k, v in fields_by_page.items()},
        "generated_mapping_code": "\n".join(mapping_lines),
    }


@router.get(
    "/current-mappings",
    summary="Get current field mappings",
    description="Returns the current COLONY_FORM_MAPPINGS from field_mapper.py",
)
async def get_current_mappings() -> Dict[str, Any]:
    """Get the current field mappings configuration."""
    from app.services.extraction.field_mapper import FieldMapper
    
    mapper = FieldMapper()
    
    return {
        "colony_form_mappings": mapper.COLONY_FORM_MAPPINGS,
        "checkbox_mappings": mapper.CHECKBOX_MAPPINGS,
        "field_mappings": mapper.FIELD_MAPPINGS,
        "total_mappings": len(mapper.COLONY_FORM_MAPPINGS) + len(mapper.CHECKBOX_MAPPINGS) + len(mapper.FIELD_MAPPINGS),
    }
