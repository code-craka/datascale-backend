from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
import time
import logging

from app.api.v1 import auth, projects, tasks, annotations, pricing, admin, quality, workforce, failure_recovery
from app.core.exceptions import AppException
from app.config import settings

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI(
    title="DataScale API",
    description="Multi-Tenant Data Annotation Platform",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc"
)

# Mount WebSocket support
try:
    from app.websockets.manager import socket_manager

    # Mount Socket.IO at /socket.io
    app.mount("/socket.io", socket_manager.socket_app)
    logger.info("WebSocket support enabled at /socket.io")
except ImportError as e:
    logger.warning(f"WebSocket support not available: {e}")
    logger.warning("Install python-socketio to enable WebSocket features")

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# GZip compression
app.add_middleware(GZipMiddleware, minimum_size=1000)


# Request timing middleware
@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    process_time = time.time() - start_time
    response.headers["X-Process-Time"] = str(process_time)
    return response


# Exception handler
@app.exception_handler(AppException)
async def app_exception_handler(request: Request, exc: AppException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.error_code,
            "message": exc.message,
            "details": exc.details
        },
    )


# Startup event
@app.on_event("startup")
async def startup():
    logger.info("Starting up DataScale API...")
    # Database tables will be created via Alembic migrations
    logger.info("DataScale API started successfully")


# Shutdown event
@app.on_event("shutdown")
async def shutdown():
    logger.info("Shutting down DataScale API...")


# Health check
@app.get("/health", tags=["system"])
async def health_check():
    return {
        "status": "healthy",
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT
    }


# Include routers
app.include_router(auth.router, prefix="/api/v1/auth", tags=["auth"])
app.include_router(projects.router, prefix="/api/v1/projects", tags=["projects"])
app.include_router(tasks.router, prefix="/api/v1/tasks", tags=["tasks"])
app.include_router(annotations.router, prefix="/api/v1/annotations", tags=["annotations"])
app.include_router(pricing.router, prefix="/api/v1/pricing", tags=["pricing"])
app.include_router(admin.router, prefix="/api/v1/admin", tags=["admin"])
app.include_router(quality.router, prefix="/api/v1/quality", tags=["quality"])
app.include_router(workforce.router, prefix="/api/v1/workforce", tags=["workforce"])
app.include_router(failure_recovery.router, prefix="/api/v1", tags=["failure_recovery"])


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )
