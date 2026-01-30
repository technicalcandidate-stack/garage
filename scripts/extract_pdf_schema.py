#!/usr/bin/env python3
"""
Simple PDF Field Schema Extractor

Extracts form fields from a PDF and generates a deterministic mapping schema.
This works locally with PyMuPDF - no external API needed.

Usage:
    python scripts/extract_pdf_schema.py /path/to/your.pdf
    
Output:
    - scripts/output/fields_raw.json - All fields with their current values
    - scripts/output/field_mappings.py - Python code ready to paste into field_mapper.py
"""

import sys
import json
from pathlib import Path

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

import fitz  # PyMuPDF


def extract_all_fields(pdf_path: str) -> list:
    """Extract all form fields from a PDF with full details."""
    doc = fitz.open(pdf_path)
    fields = []
    
    for page_num, page in enumerate(doc):
        for widget in page.widgets():
            field = {
                "name": widget.field_name,
                "type": widget.field_type_string,
                "value": widget.field_value,
                "page": page_num + 1,
                "rect": {
                    "x0": round(widget.rect.x0, 1),
                    "y0": round(widget.rect.y0, 1),
                    "x1": round(widget.rect.x1, 1),
                    "y1": round(widget.rect.y1, 1),
                },
            }
            
            # Normalize the field name for mapping
            normalized = widget.field_name.lower()
            normalized = normalized.replace(" ", "").replace("-", "").replace("_", "")
            field["normalized"] = normalized
            
            fields.append(field)
    
    doc.close()
    
    # Sort by page, then by y position (top to bottom)
    fields.sort(key=lambda f: (f["page"], f["rect"]["y0"], f["rect"]["x0"]))
    
    return fields


def infer_schema_path(field: dict, all_fields: list) -> str:
    """Infer the schema path based on field name, position, and context."""
    name = field["name"]
    normalized = field["normalized"]
    value = field.get("value", "")
    page = field["page"]
    field_type = field["type"]
    
    # === TEXT FIELDS ===
    if field_type == "Text":
        # Page 1 - Applicant Info (Text1 through Text18 typically)
        if page == 1:
            mappings = {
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
            }
            if normalized in mappings:
                return mappings[normalized]
        
        # Driver fields (typically Text54-Text64 range for first driver)
        driver_mappings = {
            "text53": "drivers.0.location_number",
            "text54": "drivers.0.name",
            "text55": "drivers.0.date_of_birth",
            "text56": "drivers.0.driver_license_number",
            "text57": "drivers.0.license_state",
        }
        if normalized in driver_mappings:
            return driver_mappings[normalized]
        
        # Coverage fields
        coverage_mappings = {
            "text87": "coverage.liability_per_accident",
            "text88": "coverage.liability_aggregate",
            "text89": "coverage.medical_payments",
            "text120": "coverage.garagekeepers",
        }
        if normalized in coverage_mappings:
            return coverage_mappings[normalized]
    
    # === CHECKBOX FIELDS ===
    if field_type == "CheckBox":
        checkbox_mappings = {
            # Entity type
            "checkbox1": "entity_individual",
            "checkbox2": "entity_partnership",
            "checkbox3": "entity_corporation",
            "checkbox4": "entity_llc",
            "checkbox5": "entity_other",
            "checkbox6": "entity_llc",
            "checkbox7": "entity_llc",
            
            # Insurance history
            "checkbox164": "insurance_history.no_known_losses",
            "checkbox165": "insurance_history.is_new_venture",
            "checkbox166": "insurance_history.has_losses",
            "checkbox168": "insurance_history.no_prior_insurance",
            "checkbox180": "insurance_history.no_known_losses",
            
            # Location
            "checkbox171": "locations.0.same_as_mailing",
            
            # Security type
            "checkbox188": "locations.0.security_none",
            "checkbox189": "locations.0.security_fence_gate",
            "checkbox190": "locations.0.security_post_cable",
            "checkbox191": "locations.0.security_in_building",
            "checkbox192": "locations.0.security_other",
        }
        if normalized in checkbox_mappings:
            return checkbox_mappings[normalized]
    
    return None


def generate_mapping_code(fields: list) -> str:
    """Generate Python code for field_mapper.py"""
    lines = []
    lines.append("# Auto-generated field mappings from PDF extraction")
    lines.append("# Copy relevant sections to field_mapper.py COLONY_FORM_MAPPINGS")
    lines.append("")
    lines.append("COLONY_FORM_MAPPINGS = {")
    
    # Group by page for readability
    fields_by_page = {}
    for f in fields:
        page = f["page"]
        if page not in fields_by_page:
            fields_by_page[page] = []
        fields_by_page[page].append(f)
    
    for page in sorted(fields_by_page.keys()):
        lines.append(f"    # === Page {page} ===")
        for f in fields_by_page[page]:
            schema_path = infer_schema_path(f, fields)
            value_str = f.get("value", "")
            if value_str and len(str(value_str)) > 30:
                value_str = str(value_str)[:30] + "..."
            
            if schema_path:
                lines.append(f'    "{f["normalized"]}": "{schema_path}",  # {f["name"]} = "{value_str}"')
            else:
                lines.append(f'    # "{f["normalized"]}": "???",  # {f["name"]} [{f["type"]}] = "{value_str}"')
        lines.append("")
    
    lines.append("}")
    return "\n".join(lines)


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/extract_pdf_schema.py /path/to/your.pdf")
        print("\nThis script extracts all form fields from a PDF and generates")
        print("a deterministic mapping schema for use in field_mapper.py")
        sys.exit(1)
    
    pdf_path = sys.argv[1]
    if not Path(pdf_path).exists():
        print(f"Error: File not found: {pdf_path}")
        sys.exit(1)
    
    print(f"Extracting fields from: {pdf_path}")
    print("=" * 70)
    
    # Extract fields
    fields = extract_all_fields(pdf_path)
    print(f"Found {len(fields)} form fields")
    
    # Count by type
    type_counts = {}
    for f in fields:
        t = f["type"]
        type_counts[t] = type_counts.get(t, 0) + 1
    
    print("\nField types:")
    for t, count in sorted(type_counts.items()):
        print(f"  {t}: {count}")
    
    # Create output directory
    output_dir = Path(__file__).parent / "output"
    output_dir.mkdir(exist_ok=True)
    
    # Save raw fields
    raw_file = output_dir / "fields_raw.json"
    with open(raw_file, "w") as f:
        json.dump(fields, f, indent=2)
    print(f"\nRaw fields saved to: {raw_file}")
    
    # Generate and save mapping code
    mapping_code = generate_mapping_code(fields)
    mapping_file = output_dir / "field_mappings.py"
    with open(mapping_file, "w") as f:
        f.write(mapping_code)
    print(f"Mapping code saved to: {mapping_file}")
    
    # Print summary of key fields
    print("\n" + "=" * 70)
    print("KEY FIELDS FOUND (with values):")
    print("=" * 70)
    
    key_patterns = ["text1", "text2", "text3", "text5", "text6", "text8", "text9", 
                   "text10", "text54", "text55", "checkbox164", "checkbox168", "checkbox171"]
    
    for f in fields:
        if f["normalized"] in key_patterns:
            schema = infer_schema_path(f, fields) or "???"
            print(f"  {f['name']:20} -> {schema:35} = '{f.get('value', '')}'")
    
    # Print the generated mapping code
    print("\n" + "=" * 70)
    print("GENERATED MAPPING CODE:")
    print("=" * 70)
    print(mapping_code[:3000])
    if len(mapping_code) > 3000:
        print(f"\n... (truncated, see {mapping_file} for full output)")


if __name__ == "__main__":
    main()
