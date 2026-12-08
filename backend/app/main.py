import os
import uuid
import shutil
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from backend.app.config import settings
from backend.app.database.session import init_db, AsyncSessionLocal
from backend.app.database.models import Repository
from backend.app.api.repositories import router as repos_router
from backend.app.api.analysis import router as analysis_router
from backend.app.api.plans import router as plans_router
from backend.app.api.tests import router as tests_router
from backend.app.api.executions import router as executions_router
from backend.app.api.diagnosis import router as diagnosis_router
from backend.app.api.repairs import router as repairs_router
from backend.app.api.verification import router as verification_router
from backend.app.api.benchmarks import router as benchmarks_router
from backend.app.api.pipeline import router as pipeline_router
from backend.app.api.settings import router as settings_router

# Helper to seed sample repository if none exists
async def seed_sample_repository():
    async with AsyncSessionLocal() as session:
        stmt = select(Repository).where(Repository.name == "FastAPI E-Commerce Core")
        res = await session.execute(stmt)
        existing = res.scalars().first()
        sample_dir = (settings.BASE_DIR / "sample_repos" / "fastapi_ecommerce").resolve()
        if not existing:
            sample_repo_id = "sample-repo-ecommerce"
            target_disk = (settings.REPOS_DIR / sample_repo_id).resolve()
            if sample_dir.exists():
                shutil.copytree(sample_dir, target_disk, dirs_exist_ok=True)
                sample_repo = Repository(
                    id=sample_repo_id,
                    name="FastAPI E-Commerce Core",
                    description="Real-world microservice with catalog API, cart management, and discount calculation rules.",
                    source_type="sample",
                    source_url="",
                    disk_path=str(target_disk),
                    primary_language="Python",
                    status="UPLOADED"
                )
                session.add(sample_repo)
                await session.commit()
        elif sample_dir.exists() and not Path(existing.disk_path).exists():
            target_disk = (settings.REPOS_DIR / existing.id).resolve()
            shutil.copytree(sample_dir, target_disk, dirs_exist_ok=True)
            existing.disk_path = str(target_disk)
            await session.commit()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize DB tables
    await init_db()
    # Seed sample repository
    await seed_sample_repository()
    yield

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Autonomous Multi-Agent AI System for Software Understanding, Test Generation, Failure Diagnosis, and Self-Healing",
    lifespan=lifespan
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Health endpoints
@app.get("/health")
@app.get("/api/health")
async def health_check():
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "llm_provider": settings.LLM_PROVIDER,
        "isolation_mode": settings.ISOLATION_MODE
    }

# Register all Routers
app.include_router(repos_router, prefix=settings.API_PREFIX)
app.include_router(analysis_router, prefix=settings.API_PREFIX)
app.include_router(plans_router, prefix=settings.API_PREFIX)
app.include_router(tests_router, prefix=settings.API_PREFIX)
app.include_router(executions_router, prefix=settings.API_PREFIX)
app.include_router(diagnosis_router, prefix=settings.API_PREFIX)
app.include_router(repairs_router, prefix=settings.API_PREFIX)
app.include_router(verification_router, prefix=settings.API_PREFIX)
app.include_router(benchmarks_router, prefix=settings.API_PREFIX)
app.include_router(pipeline_router, prefix=settings.API_PREFIX)
app.include_router(settings_router, prefix=settings.API_PREFIX)
