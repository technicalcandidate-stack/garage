"""
Applications API Endpoints

CRUD operations for garage applications.
"""

import logging
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.application import (
    GarageApplicationSchema,
    GarageApplicationCreate,
    GarageApplicationUpdate,
    GarageApplicationResponse,
)
from app.schemas.validation import ValidationResultSchema
from app.services.validation.engine import validation_engine

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post(
    "/",
    response_model=dict,
    status_code=status.HTTP_201_CREATED,
    summary="Create new application",
    description="""
Create a new garage application.

## Sources
- `pdf_upload`: Create from uploaded PDF (will trigger extraction)
- `manual_entry`: Create with provided data
- `api`: Create programmatically via API
    """,
)
async def create_application(
    request: GarageApplicationCreate,
    db: AsyncSession = Depends(get_db),
):
    """Create a new application"""
    
    if request.source == "pdf_upload" and not request.pdf_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="pdf_url is required for pdf_upload source",
        )
    
    if request.source in ["manual_entry", "api"] and not request.data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="data is required for manual_entry and api sources",
        )
    
    # TODO: Implement database storage
    from uuid import uuid4
    return {
        "id": str(uuid4()),
        "status": "DRAFT",
        "message": "Application created (database storage not yet implemented)",
    }


@router.get(
    "/{application_id}",
    response_model=GarageApplicationResponse,
    summary="Get application by ID",
)
async def get_application(
    application_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> GarageApplicationResponse:
    """Retrieve a specific application"""
    # TODO: Implement database lookup
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Database storage not yet implemented",
    )


@router.put(
    "/{application_id}",
    response_model=GarageApplicationResponse,
    summary="Update application",
)
async def update_application(
    application_id: UUID,
    updates: GarageApplicationUpdate,
    db: AsyncSession = Depends(get_db),
) -> GarageApplicationResponse:
    """Update an existing application"""
    # TODO: Implement database update
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Database storage not yet implemented",
    )


@router.delete(
    "/{application_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete application",
)
async def delete_application(
    application_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """Delete an application"""
    # TODO: Implement database deletion
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Database storage not yet implemented",
    )


@router.get(
    "/",
    response_model=List[dict],
    summary="List applications",
    description="List applications with optional filtering and pagination.",
)
async def list_applications(
    status: Optional[str] = Query(None, description="Filter by status"),
    limit: int = Query(50, ge=1, le=100, description="Maximum results"),
    offset: int = Query(0, ge=0, description="Offset for pagination"),
    db: AsyncSession = Depends(get_db),
):
    """List applications"""
    # TODO: Implement database query
    return []


@router.post(
    "/{application_id}/validate",
    response_model=ValidationResultSchema,
    summary="Validate specific application",
    description="Run validation on a stored application.",
)
async def validate_stored_application(
    application_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> ValidationResultSchema:
    """Validate a stored application"""
    # TODO: Fetch from database and validate
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Database storage not yet implemented",
    )


@router.post(
    "/{application_id}/submit",
    summary="Submit application",
    description="""
Submit an application for underwriting review.

The application must pass validation (no critical errors or errors) before submission.
    """,
)
async def submit_application(
    application_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """Submit application for underwriting"""
    # TODO: Implement submission flow
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Submission flow not yet implemented",
    )
