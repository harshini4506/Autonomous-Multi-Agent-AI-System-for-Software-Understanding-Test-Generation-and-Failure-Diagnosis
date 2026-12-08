from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.database.session import get_db
from backend.app.database.models import Repository, TestPlan, TestCase
from backend.app.schemas.common import TestCaseResponse, TestCaseApproval
from backend.app.agents.generation import TestGenerationAgent

router = APIRouter(prefix="/repositories/{repo_id}", tags=["Test Generation"])

@router.post("/generate-tests", response_model=List[TestCaseResponse])
async def generate_tests(repo_id: str, db: AsyncSession = Depends(get_db)):
    repo = await db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")

    plan_stmt = select(TestPlan).where(TestPlan.repository_id == repo_id).order_by(TestPlan.created_at.desc())
    plan_res = await db.execute(plan_stmt)
    plan = plan_res.scalars().first()
    if not plan:
        raise HTTPException(status_code=400, detail="Cannot generate tests without an existing Test Plan. Generate a plan first.")

    agent = TestGenerationAgent()
    cases = await agent.run(db, repo, plan)
    await db.commit()
    return cases

@router.get("/tests", response_model=List[TestCaseResponse])
async def list_generated_tests(repo_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(TestCase).where(TestCase.repository_id == repo_id).order_by(TestCase.created_at.desc())
    res = await db.execute(stmt)
    return list(res.scalars().all())

@router.get("/tests/{test_id}", response_model=TestCaseResponse)
async def get_test_case(repo_id: str, test_id: str, db: AsyncSession = Depends(get_db)):
    tc = await db.get(TestCase, test_id)
    if not tc or tc.repository_id != repo_id:
        raise HTTPException(status_code=404, detail="Test case not found")
    return tc

@router.post("/tests/{test_id}/approve", response_model=TestCaseResponse)
async def set_test_approval(repo_id: str, test_id: str, payload: TestCaseApproval, db: AsyncSession = Depends(get_db)):
    tc = await db.get(TestCase, test_id)
    if not tc or tc.repository_id != repo_id:
        raise HTTPException(status_code=404, detail="Test case not found")
    tc.is_approved = payload.is_approved
    await db.commit()
    await db.refresh(tc)
    return tc
