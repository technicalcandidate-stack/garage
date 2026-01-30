"""
Garage Application Validation API - Main Application Entry Point

This FastAPI application provides:
- PDF extraction from filled garage insurance applications
- Comprehensive validation with insurance domain intelligence
- Red flag detection for underwriting concerns
- Supplemental form requirement detection
"""

from contextlib import asynccontextmanager
import logging

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.api.v1.router import api_router
from app.db.session import engine
from app.models.base import Base

# Configure logging
logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager.
    
    Handles startup and shutdown events:
    - Creates database tables on startup
    - Disposes engine connections on shutdown
    """
    logger.info("Starting up Garage Validation API...")
    
    # Create database tables (use Alembic migrations in production)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        logger.info("Database tables created/verified")
    
    yield
    
    # Shutdown
    logger.info("Shutting down Garage Validation API...")
    await engine.dispose()


# Create FastAPI application
app = FastAPI(
    title=settings.APP_NAME,
    description="""
## Garage Application Validation API

A comprehensive validation system for Colony Specialty garage insurance applications.

### Features

- **PDF Extraction**: Upload filled PDF applications and extract structured data
- **Multi-Layer Validation**: Syntactic, semantic, cross-field, and business logic validation
- **Red Flag Detection**: Automatic detection of critical underwriting concerns
- **Supplemental Detection**: Identifies required supplemental questionnaires
- **Insurance Intelligence**: Domain-specific validation rules with context

### Validation Layers

1. **Syntactic**: Required fields, data types, formats
2. **Semantic**: Business naming conventions, code validity
3. **Cross-Field**: Operations totals, location-security matching
4. **Business Logic**: Hobbyist detection, plate ratios, CDL requirements
5. **Red Flags**: Plate loaning, extended test drives, street parking
6. **State-Specific**: Missouri Q8 exemption, distance thresholds
    """,
    version=settings.APP_VERSION,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routers
app.include_router(api_router, prefix=settings.API_V1_PREFIX)

# Mount static files
static_dir = Path(__file__).parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.get("/ui", tags=["UI"], include_in_schema=False)
async def serve_ui():
    """Serve the validation UI"""
    html_path = Path(__file__).parent / "static" / "index.html"
    if html_path.exists():
        return FileResponse(html_path)
    return JSONResponse({"error": "UI not found"}, status_code=404)


@app.get("/", tags=["Root"])
async def root():
    """Root endpoint - API information"""
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health", tags=["Health"])
async def health_check():
    """Health check endpoint for load balancers and monitoring"""
    return {
        "status": "healthy",
        "version": settings.APP_VERSION,
        "service": "garage-validation-api",
    }


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    """Global exception handler for unhandled errors"""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "detail": "An internal error occurred",
            "error_type": type(exc).__name__,
        },
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
    )
