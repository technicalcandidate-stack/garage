"""
Anvil PDF Field Extractor

Uploads a PDF to Anvil and extracts the field schema for deterministic mapping.
Usage: python scripts/anvil_extract_fields.py path/to/your.pdf
"""

import os
import sys
import json
import base64
import httpx
from pathlib import Path

# Anvil API Configuration
ANVIL_API_KEY = os.getenv("ANVIL_API_KEY", "l998KogvLC5oZH72lrsj6RPbU3hljYoY")
ANVIL_GRAPHQL_URL = "https://graphql.useanvil.com"


def get_auth_header():
    """Create Basic Auth header for Anvil API"""
    # Anvil uses API key as username with empty password
    credentials = f"{ANVIL_API_KEY}:"
    encoded = base64.b64encode(credentials.encode()).decode()
    return {"Authorization": f"Basic {encoded}"}


def upload_pdf_as_cast(pdf_path: str) -> dict:
    """
    Upload a PDF to Anvil as a Cast (template) and get field information.
    
    Args:
        pdf_path: Path to the PDF file
        
    Returns:
        Dict with cast EID and field information
    """
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")
    
    # Read PDF as base64
    with open(pdf_path, "rb") as f:
        pdf_base64 = base64.b64encode(f.read()).decode()
    
    # GraphQL mutation to create a Cast from PDF
    mutation = """
    mutation CreateCast($title: String!, $file: Upload) {
        createCast(
            title: $title
            file: $file
            isTemplate: true
            detectFields: true
        ) {
            eid
            title
            fieldInfo
            versionNumber
        }
    }
    """
    
    # Anvil uses multipart form for file uploads
    # First, try the REST endpoint for uploading
    headers = get_auth_header()
    
    # Try the simpler approach - use Anvil's PDF parsing endpoint
    parse_response = parse_pdf_fields(pdf_path)
    if parse_response:
        return parse_response
    
    # Alternative: Query existing casts to see structure
    return query_existing_casts()


def parse_pdf_fields(pdf_path: Path) -> dict:
    """
    Use Anvil's PDF parsing to extract field information.
    """
    headers = get_auth_header()
    
    # Read PDF
    with open(pdf_path, "rb") as f:
        pdf_bytes = f.read()
    
    # Try the cast creation via REST API
    # Anvil REST endpoint for PDF operations
    url = "https://app.useanvil.com/api/v1/parse-pdf"
    
    files = {
        "file": (pdf_path.name, pdf_bytes, "application/pdf")
    }
    
    with httpx.Client(timeout=60.0) as client:
        response = client.post(
            url,
            headers=get_auth_header(),
            files=files
        )
    
    if response.status_code == 200:
        return response.json()
    else:
        print(f"Parse PDF failed: {response.status_code}")
        print(f"Response: {response.text[:500]}")
        return None


def query_existing_casts() -> dict:
    """
    Query existing casts to get field structure.
    """
    headers = get_auth_header()
    headers["Content-Type"] = "application/json"
    
    query = """
    query GetCasts {
        currentUser {
            organizations {
                casts {
                    eid
                    title
                    fieldInfo
                }
            }
        }
    }
    """
    
    with httpx.Client(timeout=30.0) as client:
        response = client.post(
            ANVIL_GRAPHQL_URL,
            headers=headers,
            json={"query": query}
        )
    
    if response.status_code == 200:
        data = response.json()
        return data
    else:
        print(f"GraphQL query failed: {response.status_code}")
        print(f"Response: {response.text[:500]}")
        return None


def extract_fields_with_pypdfrw(pdf_path: str) -> list:
    """
    Alternative: Extract PDF form fields using PyMuPDF (already available).
    Returns deterministic field schema.
    """
    import fitz  # PyMuPDF
    
    doc = fitz.open(pdf_path)
    fields = []
    
    for page_num, page in enumerate(doc):
        for widget in page.widgets():
            field_info = {
                "name": widget.field_name,
                "type": widget.field_type_string,
                "value": widget.field_value,
                "page": page_num + 1,
                "rect": {
                    "x": round(widget.rect.x0, 2),
                    "y": round(widget.rect.y0, 2),
                    "width": round(widget.rect.width, 2),
                    "height": round(widget.rect.height, 2),
                },
                "flags": widget.field_flags,
                "label": widget.field_label or widget.field_name,
            }
            
            # Add choices for dropdown/listbox
            if widget.field_type_string in ["ComboBox", "ListBox"]:
                field_info["choices"] = widget.choice_values
            
            fields.append(field_info)
    
    doc.close()
    return fields


def generate_field_mapping_schema(fields: list) -> dict:
    """
    Generate a deterministic mapping schema from extracted fields.
    Groups fields by type and suggests schema paths.
    """
    schema = {
        "version": "1.0",
        "total_fields": len(fields),
        "fields_by_type": {},
        "fields_by_page": {},
        "suggested_mappings": {},
    }
    
    # Group by type
    for field in fields:
        field_type = field.get("type", "Unknown")
        if field_type not in schema["fields_by_type"]:
            schema["fields_by_type"][field_type] = []
        schema["fields_by_type"][field_type].append(field)
        
        # Group by page
        page = field.get("page", 1)
        if page not in schema["fields_by_page"]:
            schema["fields_by_page"][page] = []
        schema["fields_by_page"][page].append(field)
    
    # Generate suggested mappings based on common patterns
    for field in fields:
        name = field["name"]
        normalized = name.lower().replace(" ", "").replace("-", "").replace("_", "")
        
        # Suggest schema path based on common garage form fields
        suggested_path = suggest_schema_path(name, field.get("value", ""), field.get("page", 1))
        if suggested_path:
            schema["suggested_mappings"][normalized] = {
                "original_name": name,
                "normalized_name": normalized,
                "suggested_path": suggested_path,
                "field_type": field.get("type"),
                "page": field.get("page"),
                "current_value": field.get("value"),
            }
    
    return schema


def suggest_schema_path(field_name: str, value: str, page: int) -> str:
    """
    Suggest a schema path based on field name patterns and context.
    """
    name_lower = field_name.lower()
    
    # Page 1 - Applicant Information
    if page == 1:
        if any(x in name_lower for x in ["text1", "from", "start"]) and "date" not in name_lower:
            return "applicant.policy_period_from"
        if any(x in name_lower for x in ["text2", "to", "end"]) and "date" not in name_lower:
            return "applicant.policy_period_to"
        if any(x in name_lower for x in ["text3", "business", "trade", "name"]):
            return "applicant.business_trade_name"
        if any(x in name_lower for x in ["text5", "mailing", "address"]):
            return "applicant.mailing_address"
        if any(x in name_lower for x in ["text6", "city"]):
            return "applicant.city"
        if any(x in name_lower for x in ["text7", "county"]):
            return "applicant.county"
        if any(x in name_lower for x in ["text8", "state"]) and len(value) <= 2 if value else True:
            return "applicant.state"
        if any(x in name_lower for x in ["text9", "zip"]):
            return "applicant.zip_code"
        if any(x in name_lower for x in ["text10", "phone"]):
            return "applicant.phone"
        if any(x in name_lower for x in ["text11", "website", "web"]):
            return "applicant.website"
        if any(x in name_lower for x in ["text12", "contact", "inspection"]):
            return "applicant.inspection_contact"
        if any(x in name_lower for x in ["text13", "years"]) and "operation" in name_lower or "business" in name_lower:
            return "applicant.years_in_operation"
        if any(x in name_lower for x in ["text14", "experience"]):
            return "applicant.years_experience"
        if any(x in name_lower for x in ["text15", "explain"]):
            return "applicant.experience_explanation"
        if any(x in name_lower for x in ["text16", "description", "ops"]):
            return "applicant.description_of_ops"
    
    # Checkbox patterns
    if "check" in name_lower or "box" in name_lower:
        if any(x in name_lower for x in ["7", "llc"]):
            return "applicant.business_entity_type"
        if "164" in name_lower:
            return "insurance_history.no_known_losses"
        if "165" in name_lower:
            return "insurance_history.is_new_venture"
        if "168" in name_lower:
            return "insurance_history.no_prior_insurance"
        if "171" in name_lower:
            return "locations.0.same_as_mailing"
    
    # Driver-related fields
    if any(x in name_lower for x in ["driver", "text54", "text55", "text56", "text57"]):
        if "54" in name_lower or "name" in name_lower:
            return "drivers.0.name"
        if "55" in name_lower or "dob" in name_lower or "birth" in name_lower:
            return "drivers.0.date_of_birth"
        if "56" in name_lower or "license" in name_lower:
            return "drivers.0.driver_license_number"
        if "57" in name_lower:
            return "drivers.0.license_state"
    
    return None


def main():
    """Main entry point"""
    if len(sys.argv) < 2:
        print("Usage: python scripts/anvil_extract_fields.py path/to/your.pdf")
        print("\nOr provide PDF via stdin for testing")
        sys.exit(1)
    
    pdf_path = sys.argv[1]
    
    print(f"Extracting fields from: {pdf_path}")
    print("=" * 60)
    
    # Method 1: Try Anvil API
    print("\n[1] Attempting Anvil API extraction...")
    try:
        anvil_result = upload_pdf_as_cast(pdf_path)
        if anvil_result:
            print("Anvil API response:")
            print(json.dumps(anvil_result, indent=2, default=str)[:2000])
    except Exception as e:
        print(f"Anvil API failed: {e}")
    
    # Method 2: Local PyMuPDF extraction (reliable fallback)
    print("\n[2] Extracting fields locally with PyMuPDF...")
    try:
        fields = extract_fields_with_pypdfrw(pdf_path)
        print(f"Found {len(fields)} form fields")
        
        # Generate schema
        schema = generate_field_mapping_schema(fields)
        
        # Save full field list
        output_dir = Path("scripts/output")
        output_dir.mkdir(exist_ok=True)
        
        fields_file = output_dir / "pdf_fields.json"
        with open(fields_file, "w") as f:
            json.dump(fields, f, indent=2)
        print(f"\nFull field list saved to: {fields_file}")
        
        schema_file = output_dir / "field_schema.json"
        with open(schema_file, "w") as f:
            json.dump(schema, f, indent=2)
        print(f"Schema saved to: {schema_file}")
        
        # Print summary
        print("\n" + "=" * 60)
        print("FIELD SUMMARY BY TYPE:")
        print("=" * 60)
        for field_type, type_fields in schema["fields_by_type"].items():
            print(f"\n{field_type}: {len(type_fields)} fields")
            for f in type_fields[:5]:
                value = f.get("value", "")
                if value and len(str(value)) > 30:
                    value = str(value)[:30] + "..."
                print(f"  - {f['name']}: {value}")
            if len(type_fields) > 5:
                print(f"  ... and {len(type_fields) - 5} more")
        
        # Print suggested mappings for key fields
        print("\n" + "=" * 60)
        print("SUGGESTED FIELD MAPPINGS:")
        print("=" * 60)
        for normalized, mapping in list(schema["suggested_mappings"].items())[:30]:
            print(f"  '{mapping['original_name']}' -> {mapping['suggested_path']}")
            if mapping.get("current_value"):
                print(f"      Current value: {mapping['current_value'][:50] if len(str(mapping['current_value'])) > 50 else mapping['current_value']}")
        
        # Generate Python code for field mapper
        print("\n" + "=" * 60)
        print("GENERATED PYTHON MAPPING CODE:")
        print("=" * 60)
        print("\n# Copy this to field_mapper.py COLONY_FORM_MAPPINGS:")
        print("COLONY_FORM_MAPPINGS = {")
        for normalized, mapping in schema["suggested_mappings"].items():
            if mapping["suggested_path"]:
                print(f'    "{normalized}": "{mapping["suggested_path"]}",  # {mapping["original_name"]}')
        print("}")
        
    except Exception as e:
        print(f"Local extraction failed: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
