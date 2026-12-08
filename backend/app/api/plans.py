from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.database.session import get_db
from backend.app.database.models import Repository, TestPlan
from backend.app.schemas.common import TestPlanResponse, TestPlanApproval
from backend.app.agents.planning import AIPlanningAgent

router = APIRouter(prefix="/repositories/{repo_id}", tags=["AI Test Planning"])

@router.post("/plan", response_model=TestPlanResponse)
async def generate_test_plan(repo_id: str, db: AsyncSession = Depends(get_db)):
    repo = await db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")

    agent = AIPlanningAgent()
    plan = await agent.run(db, repo)
    await db.commit()
    await db.refresh(plan)
    return plan

@router.get("/plan", response_model=TestPlanResponse)
async def get_test_plan(repo_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(TestPlan).where(TestPlan.repository_id == repo_id).order_by(TestPlan.created_at.desc())
    res = await db.execute(stmt)
    plan = res.scalars().first()
    if not plan:
        raise HTTPException(status_code=404, detail="Test plan not found for this repository")
    return plan

@router.post("/plan/approve", response_model=TestPlanResponse)
async def approve_test_plan(repo_id: str, payload: TestPlanApproval, db: AsyncSession = Depends(get_db)):
    stmt = select(TestPlan).where(TestPlan.repository_id == repo_id).order_by(TestPlan.created_at.desc())
    res = await db.execute(stmt)
    plan = res.scalars().first()
    if not plan:
        raise HTTPException(status_code=404, detail="Test plan not found")

    plan.approved = payload.approved
    await db.commit()
    await db.refresh(plan)
    return plan
