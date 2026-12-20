from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.database.session import get_db, AsyncSessionLocal
from backend.app.database.models import Repository
from backend.app.schemas.common import PipelineRunRequest
from backend.app.orchestrator.state_machine import orchestrator

router = APIRouter(prefix="/repositories/{repo_id}", tags=["Autonomous Pipeline"])

@router.post("/run-full-pipeline")
async def run_full_pipeline(
    repo_id: str,
    payload: PipelineRunRequest = PipelineRunRequest(),
    db: AsyncSession = Depends(get_db)
):
    repo = await db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")

    # Run full workflow in background or synchronously
    result = await orchestrator.execute_full_pipeline(
        session=db,
        repository=repo,
        auto_approve_repairs=payload.auto_approve_repairs
    )
    return result

@router.get("/status")
async def get_pipeline_status(repo_id: str, db: AsyncSession = Depends(get_db)):
    repo = await db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    return {
        "repository_id": repo.id,
        "name": repo.name,
        "status": repo.status,
        "total_files": repo.total_files,
        "lines_of_code": repo.total_lines_of_code,
        "updated_at": repo.updated_at
    }
