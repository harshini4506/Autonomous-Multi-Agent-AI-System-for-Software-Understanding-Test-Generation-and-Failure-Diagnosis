from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.database.session import get_db
from backend.app.database.models import Repository, TestCase, TestExecution, TestResult
from backend.app.schemas.common import TestExecutionResponse, ExecutionStartRequest
from backend.app.agents.execution import TestExecutionAgent

router = APIRouter(prefix="/repositories/{repo_id}", tags=["Execution Center"])

@router.post("/execute", response_model=TestExecutionResponse)
async def trigger_test_execution(
    repo_id: str,
    payload: ExecutionStartRequest = ExecutionStartRequest(),
    db: AsyncSession = Depends(get_db)
):
    repo = await db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")

    selected_cases = None
    if payload.selected_test_ids:
        tc_stmt = select(TestCase).where(TestCase.id.in_(payload.selected_test_ids))
        tc_res = await db.execute(tc_stmt)
        selected_cases = list(tc_res.scalars().all())

    agent = TestExecutionAgent()
    execution = await agent.run(
        session=db,
        repository=repo,
        run_type=payload.run_type,
        selected_test_cases=selected_cases
    )
    await db.commit()

    # Reload with results
    stmt = select(TestExecution).where(TestExecution.id == execution.id).options(
        selectinload(TestExecution.results).selectinload(TestResult.test_case)
    )
    res = await db.execute(stmt)
    full_exec = res.scalars().first()
    return full_exec

@router.get("/executions", response_model=List[TestExecutionResponse])
async def list_executions(repo_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(TestExecution).where(TestExecution.repository_id == repo_id).options(
        selectinload(TestExecution.results).selectinload(TestResult.test_case)
    ).order_by(TestExecution.created_at.desc())
    res = await db.execute(stmt)
    return list(res.scalars().all())

@router.get("/executions/{exec_id}", response_model=TestExecutionResponse)
async def get_execution_detail(repo_id: str, exec_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(TestExecution).where(
        TestExecution.id == exec_id,
        TestExecution.repository_id == repo_id
    ).options(
        selectinload(TestExecution.results).selectinload(TestResult.test_case)
    )
    res = await db.execute(stmt)
    execution = res.scalars().first()
    if not execution:
        raise HTTPException(status_code=404, detail="Test execution not found")
    return execution
