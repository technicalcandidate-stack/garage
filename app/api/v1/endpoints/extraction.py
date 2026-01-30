"""
PDF Extraction API Endpoints

Provides endpoints for extracting data from garage application PDFs.
"""

import logging
from uuid import uuid4
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, BackgroundTasks, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.config import settings
from app.schemas.extraction import (
    ExtractionResult,
    ExtractionJobStatus,
    ExtractionStatus,
)
from app.services.extraction.extractor import PDFExtractor

logger = logging.getLogger(__name__)

router = APIRouter()

# In-memory job storage (use Redis in production)
_extraction_jobs: dict = {}


@router.post(
    "/upload",
    response_model=ExtractionJobStatus,
    summary="Upload PDF for extraction",
    description="""
Upload a garage application PDF for data extraction.

The extraction runs in the background. Use the returned `job_id` to check status.

## Supported Formats
- Native PDF (form fields will be extracted directly)
- Scanned PDF (will use OCR - Tesseract or AWS Textract)

## Process
1. Upload PDF
2. Receive job_id
3. Poll `/extraction/{job_id}/status` until complete
4. Retrieve results via `/extraction/{job_id}/result`
    """,
)
async def upload_pdf(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(..., description="PDF file to extract"),
    db: AsyncSession = Depends(get_db),
) -> ExtractionJobStatus:
    """Upload a PDF for extraction"""
    
    # Validate file
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files are accepted",
        )
    
    # Check file size
    contents = await file.read()
    if len(contents) > settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File too large. Maximum size is {settings.MAX_UPLOAD_SIZE_MB}MB",
        )
    
    # Create job
    job_id = str(uuid4())
    from datetime import datetime
    job = ExtractionJobStatus(
        job_id=job_id,
        status=ExtractionStatus.PENDING,
        created_at=datetime.utcnow(),
        progress=0,
    )
    _extraction_jobs[job_id] = {
        "status": job,
        "pdf_bytes": contents,
        "result": None,
    }
    
    # Start background extraction
    background_tasks.add_task(_run_extraction, job_id, contents)
    
    return job


async def _run_extraction(job_id: str, pdf_bytes: bytes):
    """Background task to run extraction"""
    from datetime import datetime
    
    job_data = _extraction_jobs.get(job_id)
    if not job_data:
        return
    
    try:
        # Update status to processing
        job_data["status"].status = ExtractionStatus.PROCESSING
        job_data["status"].progress = 10
        
        # Run extraction
        extractor = PDFExtractor()
        result = await extractor.extract(
            pdf_bytes=pdf_bytes,
            job_id=job_id,
        )
        
        # Update status
        job_data["status"].status = result.status
        job_data["status"].completed_at = datetime.utcnow()
        job_data["status"].progress = 100
        job_data["result"] = result
        
    except Exception as e:
        logger.error(f"Extraction job {job_id} failed: {e}")
        job_data["status"].status = ExtractionStatus.FAILED
        job_data["status"].error = str(e)
        job_data["status"].completed_at = datetime.utcnow()


@router.get(
    "/{job_id}/status",
    response_model=ExtractionJobStatus,
    summary="Get extraction job status",
)
async def get_extraction_status(job_id: str) -> ExtractionJobStatus:
    """Check the status of an extraction job"""
    
    job_data = _extraction_jobs.get(job_id)
    if not job_data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Extraction job {job_id} not found",
        )
    
    return job_data["status"]


@router.get(
    "/{job_id}/result",
    response_model=ExtractionResult,
    summary="Get extraction result",
    description="Get the extracted data from a completed extraction job.",
)
async def get_extraction_result(job_id: str) -> ExtractionResult:
    """Get the result of a completed extraction job"""
    
    job_data = _extraction_jobs.get(job_id)
    if not job_data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Extraction job {job_id} not found",
        )
    
    if job_data["status"].status == ExtractionStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_202_ACCEPTED,
            detail="Extraction is still pending",
        )
    
    if job_data["status"].status == ExtractionStatus.PROCESSING:
        raise HTTPException(
            status_code=status.HTTP_202_ACCEPTED,
            detail="Extraction is still in progress",
        )
    
    if job_data["status"].status == ExtractionStatus.FAILED:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Extraction failed: {job_data['status'].error}",
        )
    
    if not job_data["result"]:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Extraction completed but no result available",
        )
    
    return job_data["result"]


@router.post(
    "/extract-direct",
    response_model=ExtractionResult,
    summary="Extract PDF directly (synchronous)",
    description="""
Extract data from a PDF synchronously.

Use this for small files or when immediate response is needed.
For larger files, use the async upload endpoint.
    """,
)
async def extract_pdf_direct(
    file: UploadFile = File(..., description="PDF file to extract"),
) -> ExtractionResult:
    """Extract PDF data synchronously"""
    
    # Validate file
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files are accepted",
        )
    
    contents = await file.read()
    
    # Limit for synchronous processing (5MB)
    if len(contents) > 5 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File too large for synchronous extraction. Use /upload endpoint.",
        )
    
    try:
        extractor = PDFExtractor()
        result = await extractor.extract(
            pdf_bytes=contents,
            job_id=str(uuid4()),
        )
        return result
    except Exception as e:
        logger.error(f"Direct extraction failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Extraction failed: {str(e)}",
        )
