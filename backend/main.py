"""
VeriVote-AI — API Ingress & Server Bootstrapper
"""
import logging
import structlog
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from config import settings
from app.database.connection import init_db, close_db
from app.api.rest_endpoints import router as rest_router
from app.api.websocket import router as ws_router

# Structured logging setup
structlog.configure(
    wrapper_class=structlog.make_filtering_bound_logger(
        getattr(logging, settings.log_level.upper(), logging.INFO)
    ),
)
logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown lifecycle."""
    logger.info("VeriVote-AI starting up", version=settings.app_version, env=settings.environment)
    await init_db()
    logger.info("Database connections established")
    yield
    logger.info("VeriVote-AI shutting down")
    await close_db()


app = FastAPI(
    title="VeriVote-AI API",
    description="Real-Time Multi-Identity Verification & Anti-Spoofing Authentication System",
    version=settings.app_version,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

# Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=1000)

# Routers
app.include_router(rest_router, prefix="/api/v1")
app.include_router(ws_router)


@app.get("/health", tags=["System"])
async def health_check():
    return {
        "status": "healthy",
        "version": settings.app_version,
        "environment": settings.environment,
    }


@app.get("/", tags=["System"])
async def root():
    return {"message": "VeriVote-AI API — see /docs for documentation"}
