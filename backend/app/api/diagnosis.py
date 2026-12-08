from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.database.session import get_db
from backend.app.database.models import TestExecution, FailureDiagnosis
from backend.app.schemas.common import FailureDiagnosisResponse
from backend.app.agents.diagnosis import FailureDiagnosisAgent

router = APIRouter(tags=["Failure Diagnosis"])

@router.post("/executions/{exec_id}/diagnose", response_model=List[FailureDiagnosisResponse])
async def diagnose_execution_failures(exec_id: str, db: AsyncSession = Depends(get_db)):
    execution = await db.get(TestExecution, exec_id)
    if not execution:
        raise HTTPException(status_code=404, detail="Execution not found")

    agent = FailureDiagnosisAgent()
    diagnoses = await agent.run(db, execution)
    await db.commit()
    return diagnoses

@router.get("/executions/{exec_id}/diagnoses", response_model=List[FailureDiagnosisResponse])
async def get_execution_diagnoses(exec_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(FailureDiagnosis).where(FailureDiagnosis.execution_id == exec_id)
    res = await db.execute(stmt)
    return list(res.scalars().all())
