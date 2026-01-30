"""
API v1 Router

Aggregates all v1 API endpoints.
"""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    validation,
    extraction,
    applications,
    rules,
    schema,
)

api_router = APIRouter()

# Include endpoint routers
api_router.include_router(
    validation.router,
    prefix="/validation",
    tags=["Validation"],
)

api_router.include_router(
    extraction.router,
    prefix="/extraction",
    tags=["Extraction"],
)

api_router.include_router(
    applications.router,
    prefix="/applications",
    tags=["Applications"],
)

api_router.include_router(
    rules.router,
    prefix="/rules",
    tags=["Validation Rules"],
)

api_router.include_router(
    schema.router,
    prefix="/schema",
    tags=["PDF Schema"],
)
