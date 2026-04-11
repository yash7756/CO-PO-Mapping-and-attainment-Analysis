"""
FastAPI Backend Application - Main Entry Point
"""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from datetime import datetime
import logging
import time

from app.core.config import settings
from app.models.database import engine, Base
from app.api.endpoints import auth, mapping, attainment, analytics, reports, end_semester

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# Request logging middleware
class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start_time = time.time()
        logger.info(f"📥 {request.method} {request.url.path}")
        if request.url.query:
            logger.info(f"   Query params: {request.url.query}")
        
        response = await call_next(request)
        
        process_time = time.time() - start_time
        logger.info(f"📤 {request.method} {request.url.path} - Status: {response.status_code} - Time: {process_time:.3f}s")
        
        return response

# Create database tables
Base.metadata.create_all(bind=engine)

# Initialize FastAPI application
app = FastAPI(
    title="CO-PO Mapping & Attainment Analysis System",
    description="AI-powered educational outcome assessment platform",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc"
)

# Add request logging middleware
app.add_middleware(RequestLoggingMiddleware)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(
    auth.router,
    prefix="/api/auth",
    tags=["Authentication"]
)

app.include_router(
    mapping.router,
    prefix="/api/mapping",
    tags=["CO-PO Mapping"]
)

app.include_router(
    attainment.router,
    prefix="/api/attainment",
    tags=["Attainment Analysis"]
)

app.include_router(
    analytics.router,
    prefix="/api/analytics",
    tags=["Analytics"]
)

app.include_router(
    reports.router,
    prefix="/api/reports", 
    tags=["reports"]
)

app.include_router(
    end_semester.router,
    prefix="/api/end-semester",
    tags=["End Semester Exam"]
)

# Health check endpoint
@app.get("/health")
async def health_check():
    """System health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "1.0.0"
    }


# Root endpoint
@app.get("/")
async def root():
    """API root endpoint"""
    return {
        "message": "CO-PO Mapping & Attainment Analysis API",
        "version": "1.0.0",
        "documentation": "/api/docs",
        "endpoints": {
            "health": "/health",
            "docs": "/api/docs",
            "auth": "/api/auth",
            "mapping": "/api/mapping",
            "attainment": "/api/attainment",
            "analytics": "/api/analytics"
        }
    }


# Startup event
@app.on_event("startup")
async def startup_event():
    logger.info("🚀 Application startup - initializing services...")
    logger.info("✅ Application ready!")


# Shutdown event
@app.on_event("shutdown")
async def shutdown_event():
    logger.info("Application shutdown - cleaning up...")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )