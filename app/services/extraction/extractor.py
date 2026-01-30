"""
PDF Extraction Service

Extracts structured data from garage application PDFs using:
- PyMuPDF (fitz) for text extraction
- Tesseract OCR for scanned documents
- AWS Textract (optional) for enhanced extraction
"""

import io
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

import fitz  # PyMuPDF

from app.config import settings
from app.schemas.extraction import (
    ExtractionResult,
    ExtractionStatus,
    ExtractedDriver,
    ExtractedOperationBreakdown,
)
from app.services.extraction.field_mapper import FieldMapper

logger = logging.getLogger(__name__)


class PDFExtractor:
    """
    PDF extraction service for garage applications.
    
    Supports:
    - Native PDF text extraction
    - OCR for scanned documents
    - Form field extraction
    - Table extraction for drivers and operations
    - LlamaCloud AI extraction (optional)
    """
    
    def __init__(self):
        self.field_mapper = FieldMapper()
        self.use_textract = settings.USE_AWS_TEXTRACT
        self.use_llama_cloud = getattr(settings, 'USE_LLAMA_CLOUD', False)
        self.llama_api_key = getattr(settings, 'LLAMA_CLOUD_API_KEY', '')
        # New: Option to always use LlamaParse for better accuracy
        self.llama_primary = getattr(settings, 'LLAMA_PRIMARY', False)
        logger.info(f"PDFExtractor initialized: use_llama_cloud={self.use_llama_cloud}, llama_primary={self.llama_primary}, has_api_key={bool(self.llama_api_key)}")
    
    async def extract(
        self,
        pdf_path: Optional[Path] = None,
        pdf_bytes: Optional[bytes] = None,
        job_id: str = None,
    ) -> ExtractionResult:
        """
        Extract data from a PDF file.
        
        Args:
            pdf_path: Path to PDF file
            pdf_bytes: PDF file as bytes
            job_id: Unique job identifier
            
        Returns:
            Extraction result with structured data
        """
        if not pdf_path and not pdf_bytes:
            raise ValueError("Either pdf_path or pdf_bytes is required")
        
        logger.info(f"Starting extraction job {job_id}")
        
        try:
            # Open PDF and ensure we have bytes for LlamaCloud
            if pdf_path:
                doc = fitz.open(pdf_path)
                if not pdf_bytes:
                    pdf_bytes = pdf_path.read_bytes()
            else:
                doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            
            # If LLAMA_PRIMARY is enabled, use LlamaParse for ALL PDFs (better accuracy)
            if self.llama_primary and self.llama_api_key and pdf_bytes:
                logger.info("Using LlamaParse as PRIMARY extraction method")
                llama_result = await self._llama_cloud_extract_structured(pdf_bytes)
                
                if llama_result.get("structured_data"):
                    # LlamaParse returned structured data - use it directly
                    logger.info("LlamaParse returned structured data")
                    extracted_data = llama_result["structured_data"]
                    raw_text = llama_result.get("raw_text", "")
                    form_fields = {}
                    
                    # Extract drivers from structured data if present
                    drivers = extracted_data.get("drivers", [])
                    if drivers:
                        # Convert to ExtractedDriver objects
                        drivers = [ExtractedDriver(**d) if isinstance(d, dict) else d for d in drivers]
                    
                    operations = self._extract_operations_table(doc, raw_text)
                    locations = extracted_data.get("locations", [])
                    confidence_scores = {"overall": 0.9}  # High confidence for AI extraction
                    
                    doc.close()
                    
                    return ExtractionResult(
                        job_id=job_id or "direct",
                        status=ExtractionStatus.COMPLETED,
                        extracted_at=datetime.utcnow(),
                        applicant=extracted_data.get("applicant", {}),
                        underwriting=extracted_data.get("underwriting", {}),
                        operations_breakdown=operations,
                        drivers=drivers,
                        locations=locations,
                        insurance_history=extracted_data.get("insurance_history", {}),
                        risk_factors=extracted_data.get("risk_factors", {}),
                        sales_operations=extracted_data.get("sales_operations", {}),
                        service_operations=extracted_data.get("service_operations", {}),
                        coverage=extracted_data.get("coverage", {}),
                        raw_text=raw_text[:5000] if raw_text else None,
                        confidence_scores=confidence_scores,
                        warnings=["Extracted using LlamaParse AI"],
                        form_fields_debug={},
                    )
                else:
                    logger.warning("LlamaParse structured extraction failed, falling back to form fields")
            
            # Standard extraction path (form fields first, then LlamaParse as fallback)
            # Extract raw text from all pages
            raw_text = self._extract_text(doc)
            
            # Extract form fields if available
            form_fields = self._extract_form_fields(doc)
            
            # Detect if OCR is needed (scanned or flattened PDF)
            if len(raw_text.strip()) < 100 and not form_fields:
                logger.info("Document appears to be scanned, attempting OCR")
                # Try LlamaCloud first if available (better quality)
                if self.use_llama_cloud and self.llama_api_key and pdf_bytes:
                    llama_result = await self._llama_cloud_extract(pdf_bytes)
                    if llama_result.get("raw_text"):
                        raw_text = llama_result["raw_text"]
                        logger.info("Used LlamaCloud for OCR extraction")
                    else:
                        raw_text = await self._perform_ocr(doc)
                else:
                    raw_text = await self._perform_ocr(doc)
            
            # Also try LlamaCloud for PDFs with no form fields but some text
            elif not form_fields:
                logger.info(f"No form fields found. LlamaCloud enabled: {self.use_llama_cloud}, has_key: {bool(self.llama_api_key)}, has_bytes: {bool(pdf_bytes)}")
                if self.use_llama_cloud and self.llama_api_key and pdf_bytes:
                    logger.info("Calling LlamaParse for better extraction...")
                    llama_result = await self._llama_cloud_extract(pdf_bytes)
                    if llama_result.get("raw_text"):
                        raw_text = llama_result["raw_text"]
                        logger.info(f"LlamaParse returned {len(raw_text)} chars of text")
                        # Parse the LlamaParse markdown into form-like fields
                        form_fields = self._parse_llamaparse_to_fields(raw_text)
                        logger.info(f"Parsed {len(form_fields)} fields from LlamaParse output")
                    else:
                        logger.warning("LlamaParse returned no text")
            
            # Map extracted data to schema
            extracted_data = self.field_mapper.map_to_schema(raw_text, form_fields)
            logger.info(f"Mapped applicant data: {extracted_data.get('applicant', {})}")
            
            # Extract tables (drivers, operations breakdown)
            # Pass form_fields to driver extraction for better results
            drivers = self._extract_driver_table(doc, raw_text, form_fields)
            operations = self._extract_operations_table(doc, raw_text)
            
            # Extract locations from form fields
            locations = self._extract_locations(form_fields, raw_text)
            if locations:
                extracted_data["locations"] = locations
                logger.info(f"Extracted {len(locations)} locations")
            
            # Calculate confidence scores
            confidence_scores = self._calculate_confidence(extracted_data)
            
            doc.close()
            
            # Log form fields found for debugging
            if form_fields:
                logger.info(f"Found {len(form_fields)} form fields in PDF")
                # Log first 20 fields
                for name, data in list(form_fields.items())[:20]:
                    logger.info(f"  Field: '{name}' = '{data.get('value', '')}'")
                
                # Log fields that look like addresses (contain state abbreviations or zip codes)
                address_fields = {k: v for k, v in form_fields.items() 
                                  if v.get('value') and isinstance(v.get('value'), str) and 
                                  (re.search(r'\d{5}', v.get('value', '')) or  # Contains zip code
                                   re.search(r'\b[A-Z]{2}\b', v.get('value', '')))}  # Contains state
                if address_fields:
                    logger.info(f"  Potential address fields ({len(address_fields)}):")
                    for name, data in list(address_fields.items())[:10]:
                        logger.info(f"    Address field: '{name}' = '{data.get('value', '')}'")
                
                # Also log all checkboxes (they're important for validation)
                checkboxes = {k: v for k, v in form_fields.items() 
                              if v.get('type') in ['CheckBox', 'RadioButton'] and v.get('value') not in ['Off', '', None]}
                if checkboxes:
                    logger.info(f"  Active checkboxes ({len(checkboxes)}):")
                    for name, data in checkboxes.items():
                        logger.info(f"    Checkbox: '{name}' = '{data.get('value', '')}'")
            else:
                logger.warning("No form fields found in PDF - may be scanned or flattened")
            
            # Include warnings about extraction issues
            warnings = []
            if not form_fields:
                warnings.append("No fillable form fields detected. PDF may be flattened or scanned.")
            if len(raw_text.strip()) < 500:
                warnings.append("Very little text extracted. OCR quality may be poor.")
            
            return ExtractionResult(
                job_id=job_id or "direct",
                status=ExtractionStatus.COMPLETED,
                extracted_at=datetime.utcnow(),
                applicant=extracted_data.get("applicant", {}),
                underwriting=extracted_data.get("underwriting", {}),
                operations_breakdown=operations,
                drivers=drivers,
                locations=extracted_data.get("locations", []),
                insurance_history=extracted_data.get("insurance_history", {}),
                risk_factors=extracted_data.get("risk_factors", {}),
                sales_operations=extracted_data.get("sales_operations", {}),
                service_operations=extracted_data.get("service_operations", {}),
                coverage=extracted_data.get("coverage", {}),
                raw_text=raw_text[:5000] if raw_text else None,  # Truncate for storage
                confidence_scores=confidence_scores,
                warnings=warnings,
                form_fields_debug=form_fields,  # Include for debugging
            )
            
        except Exception as e:
            logger.error(f"Extraction failed: {e}")
            return ExtractionResult(
                job_id=job_id or "direct",
                status=ExtractionStatus.FAILED,
                extracted_at=datetime.utcnow(),
                warnings=[f"Extraction failed: {str(e)}"],
            )
    
    def _extract_text(self, doc: fitz.Document) -> str:
        """Extract text from all pages of PDF"""
        text_parts = []
        
        for page_num, page in enumerate(doc):
            text = page.get_text("text")
            text_parts.append(f"--- Page {page_num + 1} ---\n{text}")
        
        return "\n\n".join(text_parts)
    
    def _extract_form_fields(self, doc: fitz.Document) -> Dict[str, Any]:
        """Extract interactive form fields from PDF"""
        fields = {}
        
        for page in doc:
            # Get form widgets (interactive fields)
            for widget in page.widgets():
                field_name = widget.field_name
                field_value = widget.field_value
                field_type = widget.field_type_string
                
                if field_name and field_value:
                    fields[field_name] = {
                        "value": field_value,
                        "type": field_type,
                        "page": page.number + 1,
                    }
        
        return fields
    
    async def _perform_ocr(self, doc: fitz.Document) -> str:
        """Perform OCR on scanned document"""
        # Check if Textract should be used
        if self.use_textract:
            return await self._textract_ocr(doc)
        
        # Use Tesseract OCR
        return self._tesseract_ocr(doc)
    
    def _tesseract_ocr(self, doc: fitz.Document) -> str:
        """OCR using Tesseract"""
        try:
            import pytesseract
            from PIL import Image
        except ImportError:
            logger.warning("pytesseract or Pillow not available")
            return ""
        
        text_parts = []
        
        for page_num, page in enumerate(doc):
            # Render page to image
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))  # 2x zoom for better OCR
            img_data = pix.tobytes("png")
            
            # OCR the image
            img = Image.open(io.BytesIO(img_data))
            text = pytesseract.image_to_string(img)
            text_parts.append(f"--- Page {page_num + 1} ---\n{text}")
        
        return "\n\n".join(text_parts)
    
    async def _textract_ocr(self, doc: fitz.Document) -> str:
        """OCR using AWS Textract"""
        try:
            import boto3
        except ImportError:
            logger.warning("boto3 not available, falling back to Tesseract")
            return self._tesseract_ocr(doc)
        
        # Convert first page to bytes for Textract
        # For multi-page, would need async processing
        page = doc[0]
        pix = page.get_pixmap()
        img_bytes = pix.tobytes("png")
        
        client = boto3.client(
            'textract',
            region_name=settings.S3_REGION,
        )
        
        response = client.analyze_document(
            Document={'Bytes': img_bytes},
            FeatureTypes=['FORMS', 'TABLES'],
        )
        
        # Extract text from response
        text_parts = []
        for block in response.get('Blocks', []):
            if block['BlockType'] == 'LINE':
                text_parts.append(block.get('Text', ''))
        
        return '\n'.join(text_parts)
    
    async def _llama_cloud_extract_structured(self, pdf_bytes: bytes) -> Dict[str, Any]:
        """Extract structured data using LlamaParse with specific JSON schema"""
        try:
            import httpx
            import json
        except ImportError:
            logger.warning("httpx not available for LlamaCloud")
            return {}
        
        if not self.llama_api_key:
            return {}
        
        logger.info("Using LlamaParse for STRUCTURED extraction (primary mode)")
        
        # Define the exact schema we want LlamaParse to extract
        extraction_prompt = """You are extracting data from a Garage Liability Insurance Application form.

Extract ALL the following information and return it as valid JSON:

{
  "applicant": {
    "business_trade_name": "string - the business name/DBA",
    "mailing_address": "string - street address",
    "city": "string",
    "state": "string - 2 letter state code",
    "zip_code": "string",
    "phone": "string",
    "years_in_operation": number or null,
    "years_experience": number or null,
    "description_of_ops": "string - description of business operations",
    "business_entity_type": "string - one of: INDIVIDUAL, PARTNERSHIP, CORPORATION, LLC, OTHER",
    "policy_period_from": "string - date in YYYY-MM-DD format",
    "policy_period_to": "string - date in YYYY-MM-DD format"
  },
  "drivers": [
    {
      "location_number": number,
      "name": "string - full name",
      "date_of_birth": "string - date in YYYY-MM-DD format",
      "driver_license_number": "string",
      "license_state": "string - 2 letter state code",
      "has_cdl": boolean,
      "auto_use_code": "string - A, B, or C",
      "has_personal_auto_policy": boolean,
      "violations_accidents": "string or null",
      "status_code": number or null
    }
  ],
  "locations": [
    {
      "location_number": number,
      "address": "string - complete address with city, state, zip"
    }
  ],
  "underwriting": {
    "gross_receipts_sales": number or null,
    "gross_receipts_service": number or null
  },
  "insurance_history": {
    "no_known_losses": boolean,
    "has_losses": boolean,
    "current_carrier": "string or null",
    "prior_carrier": "string or null"
  }
}

IMPORTANT:
- Convert ALL dates to YYYY-MM-DD format (e.g., 08/26/1952 becomes 1952-08-26)
- Extract ALL drivers listed in the driver table
- Extract ALL garage locations
- Return ONLY valid JSON, no markdown or explanation"""

        try:
            async with httpx.AsyncClient(timeout=180.0) as client:
                upload_response = await client.post(
                    "https://api.cloud.llamaindex.ai/api/v1/parsing/upload",
                    headers={
                        "Authorization": f"Bearer {self.llama_api_key}",
                        "Accept": "application/json",
                    },
                    files={"file": ("application.pdf", pdf_bytes, "application/pdf")},
                    data={
                        "parsing_instruction": extraction_prompt,
                        "result_type": "markdown",
                    },
                )
                
                if upload_response.status_code not in [200, 201]:
                    logger.error(f"LlamaParse upload failed: {upload_response.status_code}")
                    return {}
                
                result = upload_response.json()
                job_id = result.get("id")
                logger.info(f"LlamaParse structured job created: {job_id}")
                
                if not job_id:
                    return {}
                
                # Poll for completion
                import asyncio
                for attempt in range(60):
                    await asyncio.sleep(2)
                    
                    status_response = await client.get(
                        f"https://api.cloud.llamaindex.ai/api/v1/parsing/job/{job_id}",
                        headers={"Authorization": f"Bearer {self.llama_api_key}"},
                    )
                    
                    if status_response.status_code != 200:
                        continue
                    
                    status = status_response.json()
                    job_status = status.get("status", "").upper()
                    
                    if job_status in ["SUCCESS", "COMPLETED"]:
                        result_response = await client.get(
                            f"https://api.cloud.llamaindex.ai/api/v1/parsing/job/{job_id}/result/markdown",
                            headers={"Authorization": f"Bearer {self.llama_api_key}"},
                        )
                        
                        if result_response.status_code == 200:
                            result_data = result_response.json()
                            markdown_text = result_data.get("markdown", "")
                            
                            # Try to extract JSON from the markdown
                            structured_data = self._extract_json_from_text(markdown_text)
                            
                            if structured_data:
                                logger.info(f"LlamaParse structured extraction successful")
                                return {
                                    "structured_data": structured_data,
                                    "raw_text": markdown_text,
                                }
                            else:
                                # Fall back to text parsing
                                logger.warning("Could not extract JSON, using text parsing")
                                form_fields = self._parse_llamaparse_to_fields(markdown_text)
                                return {
                                    "raw_text": markdown_text,
                                    "form_fields": form_fields,
                                }
                        break
                    elif job_status in ["ERROR", "FAILED"]:
                        logger.error(f"LlamaParse job failed: {status}")
                        break
                
                return {}
                
        except Exception as e:
            logger.error(f"LlamaParse structured extraction failed: {e}")
            return {}
    
    def _extract_json_from_text(self, text: str) -> Optional[Dict[str, Any]]:
        """Extract JSON object from markdown text"""
        import json
        
        # Try to find JSON block in markdown
        json_patterns = [
            r'```json\s*([\s\S]*?)\s*```',  # ```json ... ```
            r'```\s*([\s\S]*?)\s*```',       # ``` ... ```
            r'\{[\s\S]*"applicant"[\s\S]*\}',  # Raw JSON with applicant key
        ]
        
        for pattern in json_patterns:
            match = re.search(pattern, text)
            if match:
                try:
                    json_str = match.group(1) if '```' in pattern else match.group(0)
                    data = json.loads(json_str)
                    if isinstance(data, dict) and ('applicant' in data or 'drivers' in data):
                        return data
                except json.JSONDecodeError:
                    continue
        
        return None
    
    async def _llama_cloud_extract(self, pdf_bytes: bytes) -> Dict[str, Any]:
        """Extract data using LlamaParse API for better OCR and understanding"""
        try:
            import httpx
        except ImportError:
            logger.warning("httpx not available for LlamaCloud")
            return {}
        
        if not self.llama_api_key:
            logger.warning("LlamaCloud API key not configured")
            return {}
        
        logger.info("Using LlamaParse for enhanced PDF extraction")
        
        try:
            # Upload to LlamaParse for parsing
            async with httpx.AsyncClient(timeout=180.0) as client:
                # First, upload the file to LlamaParse
                upload_response = await client.post(
                    "https://api.cloud.llamaindex.ai/api/v1/parsing/upload",
                    headers={
                        "Authorization": f"Bearer {self.llama_api_key}",
                        "Accept": "application/json",
                    },
                    files={"file": ("application.pdf", pdf_bytes, "application/pdf")},
                )
                
                logger.info(f"LlamaParse upload response status: {upload_response.status_code}")
                
                if upload_response.status_code not in [200, 201]:
                    logger.error(f"LlamaParse upload failed: {upload_response.status_code} - {upload_response.text}")
                    return {}
                
                result = upload_response.json()
                job_id = result.get("id")
                
                logger.info(f"LlamaParse job created: {job_id}")
                
                if not job_id:
                    logger.error(f"No job ID returned from LlamaParse: {result}")
                    return {}
                
                # Poll for completion
                import asyncio
                for attempt in range(60):  # Max 60 attempts (2 minutes)
                    await asyncio.sleep(2)
                    
                    status_response = await client.get(
                        f"https://api.cloud.llamaindex.ai/api/v1/parsing/job/{job_id}",
                        headers={
                            "Authorization": f"Bearer {self.llama_api_key}",
                            "Accept": "application/json",
                        },
                    )
                    
                    if status_response.status_code != 200:
                        logger.warning(f"LlamaParse status check failed: {status_response.status_code}")
                        continue
                    
                    status = status_response.json()
                    job_status = status.get("status", "").upper()
                    logger.debug(f"LlamaParse job status (attempt {attempt}): {job_status}")
                    
                    if job_status == "SUCCESS" or job_status == "COMPLETED":
                        # Get the result as markdown
                        result_response = await client.get(
                            f"https://api.cloud.llamaindex.ai/api/v1/parsing/job/{job_id}/result/markdown",
                            headers={
                                "Authorization": f"Bearer {self.llama_api_key}",
                                "Accept": "application/json",
                            },
                        )
                        
                        if result_response.status_code == 200:
                            result_data = result_response.json()
                            markdown_text = result_data.get("markdown", "") or result_data.get("text", "")
                            logger.info(f"LlamaParse extraction successful, got {len(markdown_text)} chars")
                            return {"markdown": markdown_text, "raw_text": markdown_text}
                        else:
                            logger.error(f"LlamaParse result fetch failed: {result_response.status_code}")
                        break
                    elif job_status in ["ERROR", "FAILED"]:
                        logger.error(f"LlamaParse job failed: {status}")
                        break
                    elif job_status == "PENDING" or job_status == "PROCESSING":
                        continue
                
                logger.warning("LlamaParse job timed out or failed")
                return {}
                
        except Exception as e:
            logger.error(f"LlamaCloud extraction failed: {e}")
            return {}
    
    def _extract_driver_table(
        self,
        doc: fitz.Document,
        text: str,
        form_fields: Optional[Dict[str, Any]] = None,
    ) -> List[ExtractedDriver]:
        """Extract driver information from the driver table on page 2-3"""
        drivers = []
        
        # First, try to extract drivers from form fields (most reliable)
        if form_fields is None:
            form_fields = self._extract_form_fields(doc)
        
        drivers_from_fields = self._extract_drivers_from_form_fields(form_fields)
        
        if drivers_from_fields:
            logger.info(f"Successfully extracted {len(drivers_from_fields)} drivers from form fields")
            return drivers_from_fields
        
        logger.warning("No drivers found in form fields, falling back to text extraction")
        
        # Try multiple patterns for driver extraction from LlamaParse text
        
        # Pattern 1: Markdown table format
        # | 1 | John Smith | 01/15/1980 | DL123456 | GA | N | B | Y | None | FT | 1 |
        driver_table_pattern = re.compile(
            r'\|\s*(\d)\s*\|'  # Location number
            r'\s*([A-Za-z][A-Za-z\s]+[A-Za-z])\s*\|'  # Name
            r'\s*(\d{1,2}/\d{1,2}/\d{2,4})\s*\|'  # DOB
            r'\s*([A-Z0-9]{5,})\s*\|'  # DL#
            r'\s*([A-Z]{2})\s*\|',  # State
            re.IGNORECASE
        )
        
        for match in driver_table_pattern.finditer(text):
            name = match.group(2).strip()
            garbage_names = ['page', 'envelope', 'medical', 'payments', 'contractors', 'miles', 'road', 'for', 'check', 'loss', 'sign', 'name', 'date']
            if name.lower() in garbage_names or len(name) < 3:
                continue
            
            parsed_dob = self._parse_date(match.group(3))
            drivers.append(ExtractedDriver(
                location_number=int(match.group(1)),
                name=name,
                date_of_birth=parsed_dob,
                driver_license_number=match.group(4),
                license_state=match.group(5).upper(),
                confidence=0.8,
            ))
        
        # Pattern 2: Look for driver data in text with name + DOB pattern
        # e.g., "1    John Smith    01/15/1980    DL123456789    GA"
        if not drivers:
            driver_text_pattern = re.compile(
                r'^\s*(\d)\s+'  # Location number
                r'([A-Z][a-z]+\s+[A-Z][a-z]+)\s+'  # First Last name
                r'(\d{1,2}/\d{1,2}/\d{2,4})\s+'  # DOB
                r'([A-Z0-9]{6,})\s+'  # DL# 
                r'([A-Z]{2})\s',  # State
                re.MULTILINE
            )
            
            for match in driver_text_pattern.finditer(text):
                name = match.group(2).strip()
                garbage_names = ['page', 'envelope', 'medical', 'payments', 'contractors']
                if name.lower() in garbage_names or len(name) < 5:
                    continue
                
                parsed_dob = self._parse_date(match.group(3))
                drivers.append(ExtractedDriver(
                    location_number=int(match.group(1)),
                    name=name,
                    date_of_birth=parsed_dob,
                    driver_license_number=match.group(4),
                    license_state=match.group(5).upper(),
                    confidence=0.7,
                ))
        
        logger.info(f"Extracted {len(drivers)} drivers from text patterns")
        return drivers
    
    def _extract_drivers_from_form_fields(
        self,
        form_fields: Dict[str, Any],
    ) -> List[ExtractedDriver]:
        """Extract driver information from Colony Specialty form fields"""
        drivers = []
        
        # Normalize field names first (lowercase, remove all special chars)
        normalized_fields = {}
        for field_name, field_data in form_fields.items():
            # Normalize: lowercase, remove spaces, dashes, underscores
            normalized = field_name.lower().replace(" ", "").replace("-", "").replace("_", "")
            value = field_data.get("value") if isinstance(field_data, dict) else field_data
            if value and str(value).strip():
                normalized_fields[normalized] = str(value).strip()
        
        logger.info(f"Normalized {len(normalized_fields)} form fields for driver extraction")
        
        # Log key driver fields we're looking for
        driver_name_fields = ["garapp121042361", "text54", "text64"]
        for key in driver_name_fields:
            if key in normalized_fields:
                logger.info(f"  Found driver name field '{key}': '{normalized_fields[key]}'")
        
        # Define all driver field patterns to check (using normalized keys)
        all_driver_patterns = [
            # Text54-63 format (GAR-APP121-0525)
            {"name": "text54", "dob": "text55", "dl_number": "text56", "license_state": "text57",
             "cdl": "text58", "auto_use": "text59", "pap": "text60", "violations": "text61",
             "employment": "text62", "status": "text63"},
            {"name": "text64", "dob": "text65", "dl_number": "text66", "license_state": "text67",
             "cdl": "text68", "auto_use": "text69", "pap": "text70", "violations": "text71",
             "employment": "text72", "status": "text73"},
            {"name": "text74", "dob": "text75", "dl_number": "text76", "license_state": "text77",
             "cdl": "text78", "auto_use": "text79", "pap": "text80", "violations": "text81",
             "employment": "text82", "status": "text83"},
            
            # GARAPP121-0423 format - normalized keys (no dashes or underscores)
            {"location": "garapp121042360", "name": "garapp121042361", "dob": "garapp121042362",
             "dl_number": "garapp121042363", "license_state": "garapp121042364",
             "cdl": "garapp121042365", "auto_use": "garapp121042366", "pap": "garapp121042367",
             "violations": "garapp121042368", "employment": "garapp121042369", "status": "garapp121042370"},
            {"location": "garapp121042371", "name": "garapp121042372", "dob": "garapp121042373",
             "dl_number": "garapp121042374", "license_state": "garapp121042375",
             "cdl": "garapp121042376", "auto_use": "garapp121042377", "pap": "garapp121042378",
             "violations": "garapp121042379", "employment": "garapp121042380", "status": "garapp121042381"},
        ]
        
        for pattern in all_driver_patterns:
            # Check if this driver has a name
            name_field = pattern.get("name", "")
            name = normalized_fields.get(name_field)
            
            if not name:
                continue
            
            logger.debug(f"Found driver with name field {name_field}: {name}")
            
            # Extract other fields
            def get_field(key):
                field_name = pattern.get(key, "")
                return normalized_fields.get(field_name)
            
            location = get_field("location")
            dob = get_field("dob")
            dl_number = get_field("dl_number")
            license_state = get_field("license_state")
            cdl = get_field("cdl")
            auto_use = get_field("auto_use")
            pap = get_field("pap")
            violations = get_field("violations")
            employment = get_field("employment")
            status = get_field("status")
            
            # Parse date of birth to ISO format
            parsed_dob = self._parse_date(dob) if dob else None
            
            driver = ExtractedDriver(
                location_number=int(location) if location and location.isdigit() else 1,
                name=name,
                date_of_birth=parsed_dob,
                driver_license_number=dl_number,
                license_state=license_state.upper()[:2] if license_state else None,
                has_cdl=cdl.upper() in ['Y', 'YES'] if cdl else False,
                auto_use_code=auto_use.upper() if auto_use and auto_use.upper() in ['A', 'B', 'C'] else None,
                has_personal_auto_policy=pap.upper() in ['Y', 'YES'] if pap else None,
                violations_accidents=violations if violations and violations.upper() != 'N/A' else None,
                employment_type='FULL_TIME' if employment and employment.upper() in ['F', 'FT', 'FULL'] else 'PART_TIME' if employment else None,
                status_code=int(status) if status and status.isdigit() else None,
                confidence=0.9,
            )
            
            drivers.append(driver)
        
        logger.info(f"Extracted {len(drivers)} drivers from form fields")
        return drivers
    
    def _parse_llamaparse_to_fields(self, markdown_text: str) -> Dict[str, Any]:
        """Parse LlamaParse markdown output into form-like fields for the mapper"""
        fields = {}
        
        # Extract from markdown tables: | Key | Value |
        table_patterns = [
            (r'\|\s*Business\s*(?:Trade\s*)?Name\s*\|\s*([^|]+)\|', 'business_trade_name'),
            (r'\|\s*Trade\s*Name\s*\|\s*([^|]+)\|', 'business_trade_name'),
            (r'\|\s*Mailing\s*Address\s*\|\s*([^|]+)\|', 'mailing_address'),
            (r'\|\s*City\s*\|\s*([^|]+)\|', 'city'),
            (r'\|\s*County\s*\|\s*([^|]+)\|', 'county'),
            (r'\|\s*State\s*\|\s*([^|]+)\|', 'state'),
            (r'\|\s*Zip\s*Code\s*\|\s*([^|]+)\|', 'zip_code'),
            (r'\|\s*Phone\s*\|\s*([^|]+)\|', 'phone'),
            (r'\|\s*Inspection\s*Contact[^|]*\|\s*([^|]+)\|', 'inspection_contact'),
            (r'\|\s*Years\s*(?:of\s*)?Experience[^|]*\|\s*(\d+)', 'years_experience'),
            (r'\|\s*Years\s*(?:this\s*)?business[^|]*\|\s*(\d+)', 'years_in_operation'),
        ]
        
        for pattern, field_name in table_patterns:
            match = re.search(pattern, markdown_text, re.IGNORECASE)
            if match:
                value = match.group(1).strip()
                # Clean up markdown artifacts
                value = re.sub(r'[_\\]+', '', value).strip()
                if value and value not in ['%', '-', '']:
                    fields[field_name] = {"value": value, "type": "Text", "page": 1}
                    logger.info(f"LlamaParse field: {field_name} = {value[:50]}...")
        
        # Extract from plain text patterns
        text_patterns = [
            (r'Description\s*of\s*Operations[:\s]*([^\n]+)', 'description_of_ops'),
            (r'Policy\s*Period[^:]*:\s*From\s*([0-9/\-]+)', 'policy_period_from'),
            (r'(?:Policy[^T]*)?To\s+(\d{1,2}/\d{1,2}/\d{2,4})', 'policy_period_to'),
            (r'(?:Dealer|Sales)[:\s]*\$?\s*([\d,]+)', 'gross_receipts_sales'),
            (r'Service/Repairs[:\s]*\$?\s*([\d,]+)', 'gross_receipts_service'),
            (r'Website[^:]*:\s*(?:http://)?(?:www\.)?([^\s\n]+)', 'website'),
            (r'Years\s*(?:of\s*)?Experience[:\s]*(\d+)', 'years_experience'),
            (r'Years\s*(?:this\s*)?business[^:]*operation[:\s]*(\d+)', 'years_in_operation'),
        ]
        
        # Also try to extract address components
        address_patterns = [
            (r'Mailing\s*Address[:\s]*([^\n,]+(?:,\s*[^\n]+)?)', 'mailing_address'),
            (r'City[:\s]*([A-Za-z\s]+?)(?:\s*State|\s*County|\n)', 'city'),
            (r'State[:\s]*([A-Z]{2})', 'state'),
            (r'Zip\s*(?:Code)?[:\s]*(\d{5}(?:-\d{4})?)', 'zip_code'),
            (r'Phone[:\s]*([\d\-\(\)\s]+)', 'phone'),
        ]
        text_patterns.extend(address_patterns)
        
        for pattern, field_name in text_patterns:
            if field_name not in fields:
                match = re.search(pattern, markdown_text, re.IGNORECASE)
                if match:
                    value = match.group(1).strip()
                    if value and len(value) > 1:
                        fields[field_name] = {"value": value, "type": "Text", "page": 1}
                        logger.info(f"LlamaParse text field: {field_name} = {value[:50]}...")
        
        # Try to extract business name from header if not found in table
        if 'business_trade_name' not in fields:
            # Look for pattern like "Lawson Auto Sales And Service DBA Lawson Auto Center Inc."
            name_match = re.search(r'([A-Z][A-Za-z\s]+(?:DBA|Inc\.|LLC|Corp\.?)[A-Za-z\s\.]*)', markdown_text)
            if name_match:
                fields['business_trade_name'] = {"value": name_match.group(1).strip(), "type": "Text", "page": 1}
        
        # Extract entity type
        if re.search(r'■\s*Corporation|Corporation\s*■|\bCorporation\b.*checked', markdown_text, re.IGNORECASE):
            fields['entity_type'] = {"value": "CORPORATION", "type": "CheckBox", "page": 1}
        elif re.search(r'■\s*LLC|LLC\s*■', markdown_text, re.IGNORECASE):
            fields['entity_type'] = {"value": "LLC", "type": "CheckBox", "page": 1}
        elif re.search(r'■\s*Partnership|Partnership\s*■', markdown_text, re.IGNORECASE):
            fields['entity_type'] = {"value": "PARTNERSHIP", "type": "CheckBox", "page": 1}
        elif re.search(r'■\s*Individual|Individual\s*■', markdown_text, re.IGNORECASE):
            fields['entity_type'] = {"value": "INDIVIDUAL", "type": "CheckBox", "page": 1}
        
        logger.info(f"Parsed {len(fields)} fields from LlamaParse markdown")
        return fields
    
    def _extract_locations(self, form_fields: Dict[str, Any], raw_text: str) -> List[Dict[str, Any]]:
        """Extract garage operation locations from form fields"""
        locations = []
        
        # Normalize field names
        normalized_fields = {}
        for field_name, field_data in form_fields.items():
            normalized = field_name.lower().replace(" ", "").replace("-", "").replace("_", "")
            value = field_data.get("value") if isinstance(field_data, dict) else field_data
            if value and str(value).strip():
                normalized_fields[normalized] = str(value).strip()
        
        # Location field patterns for GARAPP121-0423 format
        # Field 238 is typically Location 1 address
        # Security checkboxes: None, Fence & Gate, Post & Cable, In Building, Other
        location_patterns = [
            {
                "address": "garapp1210423238", 
                "number": 1,
                "security_none": "garapp1210423330",
                "security_fence": "garapp1210423331", 
                "security_post": "garapp1210423332",
                "security_building": "garapp1210423333",
                "security_other": "garapp1210423334",
                "security_other_text": "garapp1210423337",
            },
            {
                "address": "garapp1210423240", 
                "number": 2,
                "security_none": "garapp1210423338",
                "security_fence": "garapp1210423339",
                "security_post": "garapp1210423340",
                "security_building": "garapp1210423341",
                "security_other": "garapp1210423342",
                "security_other_text": "garapp1210423343",
            },
            {
                "address": "garapp1210423242", 
                "number": 3,
                "security_none": "garapp1210423344",
                "security_fence": "garapp1210423345",
                "security_post": "garapp1210423346",
                "security_building": "garapp1210423347",
                "security_other": "garapp1210423348",
                "security_other_text": "garapp1210423349",
            },
            {
                "address": "garapp1210423244", 
                "number": 4,
                "security_none": "garapp1210423350",
                "security_fence": "garapp1210423351",
                "security_post": "garapp1210423352",
                "security_building": "garapp1210423353",
                "security_other": "garapp1210423354",
                "security_other_text": "garapp1210423355",
            },
            # Text format (GAR-APP121-0525 / older Text# format)
            {"address": "text19", "number": 1},
            {"address": "text20", "number": 2},
            {"address": "text21", "number": 3},
            {"address": "text22", "number": 4},
        ]
        
        # Check for "Same as Mailing" checkbox (common in Text# format forms)
        # If checked, use mailing address (text5) as location 1
        same_as_mailing_keys = ["checkbox165", "checkbox171", "checkbox173", "checkbox180", "checkbox181"]
        for key in same_as_mailing_keys:
            if normalized_fields.get(key, "").lower() in ["yes", "on", "true", "1"]:
                mailing_address = normalized_fields.get("text5", "")
                if mailing_address and len(mailing_address) > 5:
                    logger.info(f"Location 1 same as mailing: {mailing_address[:50]}...")
                    
                    # Also extract security type for Location 1 (Q18 checkboxes for Text# format)
                    security_type = None
                    security_other_text = None
                    
                    # Text# format security checkboxes (typically 188-192 range)
                    security_checkbox_map = {
                        "checkbox188": "None",
                        "checkbox189": "Fence & Gate",
                        "checkbox190": "Post & Cable", 
                        "checkbox191": "In Building",
                        "checkbox192": "Other",
                    }
                    
                    for checkbox_key, sec_type in security_checkbox_map.items():
                        if normalized_fields.get(checkbox_key, "").lower() in ["yes", "on", "true", "1"]:
                            if security_type is None:
                                security_type = sec_type
                            elif sec_type == "Other":
                                # If "Other" is also checked, combine them
                                security_type = f"{security_type}, Other"
                    
                    # Look for security description text field
                    security_other_text = normalized_fields.get("text193", "") or normalized_fields.get("text194", "")
                    
                    location_data = {
                        "location_number": 1,
                        "address": mailing_address.strip(),
                        "confidence": 0.9,
                    }
                    
                    if security_type:
                        location_data["security_type"] = security_type
                        logger.info(f"  Security type for location 1: {security_type}")
                    if security_other_text:
                        location_data["security_other"] = security_other_text
                        
                    locations.append(location_data)
                break
        
        for pattern in location_patterns:
            address_field = pattern["address"]
            address = normalized_fields.get(address_field)
            
            if address and len(address) > 5:
                logger.info(f"Found location {pattern['number']}: {address[:50]}...")
                
                # Determine security type
                security_type = None
                security_other_text = None
                
                if pattern.get("security_none") and normalized_fields.get(pattern["security_none"]) in ["On", "Yes", "1", "true"]:
                    security_type = "None"
                elif pattern.get("security_fence") and normalized_fields.get(pattern["security_fence"]) in ["On", "Yes", "1", "true"]:
                    security_type = "Fence & Gate"
                elif pattern.get("security_post") and normalized_fields.get(pattern["security_post"]) in ["On", "Yes", "1", "true"]:
                    security_type = "Post & Cable"
                elif pattern.get("security_building") and normalized_fields.get(pattern["security_building"]) in ["On", "Yes", "1", "true"]:
                    security_type = "In Building"
                elif pattern.get("security_other") and normalized_fields.get(pattern["security_other"]) in ["On", "Yes", "1", "true"]:
                    security_type = "Other"
                    security_other_text = normalized_fields.get(pattern.get("security_other_text", ""))
                
                # If security type not found via specific fields, check for any "On" checkbox in the 330s range
                if not security_type:
                    # Check common security checkbox patterns
                    for key, val in normalized_fields.items():
                        if "332" in key and val in ["On", "Yes", "1", "true"]:
                            security_type = "Other"  # 332 is often "Other" checkbox
                            # Look for description in 337
                            security_other_text = normalized_fields.get("garapp1210423337", "")
                            break
                        elif "336" in key and val in ["On", "Yes", "1", "true"]:
                            security_type = "In Building"
                            break
                
                location_data = {
                    "location_number": pattern["number"],
                    "address": address,
                    "confidence": 0.9,
                }
                
                if security_type:
                    location_data["security_type"] = security_type
                    logger.info(f"  Security type for location {pattern['number']}: {security_type}")
                if security_other_text:
                    location_data["security_other"] = security_other_text
                    logger.info(f"  Security description: {security_other_text[:50]}...")
                    
                locations.append(location_data)
        
        # If no locations found from form fields, try to extract from raw text
        if not locations and raw_text:
            # Look for location patterns in text like "1) 112 North Cincinnati..."
            location_regex = re.compile(
                r'(?:^|\n)\s*(\d)\)\s*([A-Z0-9][^,\n]{10,}(?:,\s*[A-Z][a-z]+)?(?:,?\s*[A-Z]{2})?\s*\d{5})',
                re.MULTILINE | re.IGNORECASE
            )
            for match in location_regex.finditer(raw_text):
                loc_num = int(match.group(1))
                address = match.group(2).strip()
                if address and len(address) > 10:
                    logger.info(f"Found location {loc_num} from text: {address[:50]}...")
                    locations.append({
                        "location_number": loc_num,
                        "address": address,  # Changed from full_address to match schema
                        "confidence": 0.7,
                    })
        
        return locations
    
    def _parse_date(self, date_str: str) -> Optional[str]:
        """Parse date string to ISO format (YYYY-MM-DD)"""
        if not date_str:
            return None
        
        date_str = str(date_str).strip()
        
        # Try common date formats
        formats = [
            "%m/%d/%Y",  # 08/01/1968
            "%m/%d/%y",  # 08/01/68
            "%Y-%m-%d",  # 1968-08-01 (already ISO)
            "%d/%m/%Y",  # 01/08/1968
            "%d-%m-%Y",  # 01-08-1968
            "%m-%d-%Y",  # 08-01-1968
            "%B %d, %Y", # August 01, 1968
            "%b %d, %Y", # Aug 01, 1968
        ]
        
        for fmt in formats:
            try:
                dt = datetime.strptime(date_str, fmt)
                return dt.date().isoformat()  # Returns YYYY-MM-DD
            except ValueError:
                continue
        
        logger.warning(f"Could not parse date: {date_str}")
        return None
    
    def _extract_operations_table(
        self,
        doc: fitz.Document,
        text: str,
    ) -> List[ExtractedOperationBreakdown]:
        """Extract operations breakdown from the table on page 1"""
        operations = []
        
        # Operation types to look for
        operation_types = [
            ("Private Passenger Auto", "private_passenger"),
            ("Commercial Vehicle", "commercial_vehicles"),
            ("Motorcycle", "motorcycle"),
            ("Boat", "boats"),
            ("RV", "rvs"),
            ("Golf Cart", "golf_carts"),
            ("Antique", "antique_classic"),
            ("Salvage", "salvage"),
            ("Valet", "valet"),
            ("Towing", "towing"),
            ("Storage", "storage"),
        ]
        
        # Pattern for percentage values
        pct_pattern = re.compile(r'(\d{1,3})%?\s*(\d{1,3})?%?')
        
        for display_name, code in operation_types:
            # Search for this operation type in the text
            pattern = re.compile(
                rf'{display_name}[^\d]*(\d{{1,3}})%?\s*(\d{{1,3}})?%?',
                re.IGNORECASE
            )
            
            match = pattern.search(text)
            if match:
                repair_pct = float(match.group(1)) if match.group(1) else None
                sales_pct = float(match.group(2)) if match.group(2) else None
                
                if repair_pct or sales_pct:
                    operations.append(ExtractedOperationBreakdown(
                        operation_type=code,
                        repair_pct=repair_pct,
                        sales_pct=sales_pct,
                        confidence=0.7,
                    ))
        
        return operations
    
    def _calculate_confidence(
        self,
        extracted_data: Dict[str, Any],
    ) -> Dict[str, float]:
        """Calculate per-section confidence scores"""
        scores = {}
        
        sections = [
            "applicant", "underwriting", "insurance_history",
            "risk_factors", "sales_operations", "service_operations",
            "coverage",
        ]
        
        for section in sections:
            data = extracted_data.get(section, {})
            if isinstance(data, dict):
                # Calculate based on filled fields
                total_fields = len(data)
                filled_fields = sum(1 for v in data.values() if v is not None and v != "")
                scores[section] = filled_fields / total_fields if total_fields > 0 else 0.0
            else:
                scores[section] = 0.0
        
        return scores
