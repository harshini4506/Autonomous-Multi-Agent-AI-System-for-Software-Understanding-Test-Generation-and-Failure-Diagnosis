from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.database.session import get_db
from backend.app.database.models import RepairProposal, VerificationRun, FailureDiagnosis, TestExecution, Repository
from backend.app.schemas.common import VerificationRunResponse
from backend.app.agents.verification import VerificationAgent

router = APIRouter(tags=["Verification"])

@router.post("/repairs/{repair_id}/verify", response_model=VerificationRunResponse)
async def verify_repair(repair_id: str, db: AsyncSession = Depends(get_db)):
    proposal = await db.get(RepairProposal, repair_id)
    if not proposal:
        raise HTTPException(status_code=404, detail="Repair proposal not found")
    if proposal.status != "APPLIED":
        raise HTTPException(
            status_code=409,
            detail="Only an applied repair proposal can be verified.",
        )

    diagnosis = await db.get(FailureDiagnosis, proposal.diagnosis_id)
    if not diagnosis:
        raise HTTPException(status_code=404, detail="Diagnosis not found")

    execution = await db.get(TestExecution, diagnosis.execution_id)
    if not execution:
        raise HTTPException(status_code=404, detail="Execution not found")

    repository = await db.get(Repository, execution.repository_id)
    if not repository:
        raise HTTPException(status_code=404, detail="Repository not found")

    agent = VerificationAgent()
    v_run = await agent.run(
        session=db,
        proposal=proposal,
        repository=repository,
        workspace_path=execution.workspace_path
    )
    await db.commit()
    await db.refresh(v_run)
    return v_run

@router.get("/repairs/{repair_id}/verification", response_model=VerificationRunResponse)
async def get_repair_verification(repair_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(VerificationRun).where(VerificationRun.repair_proposal_id == repair_id).order_by(VerificationRun.created_at.desc())
    res = await db.execute(stmt)
    v_run = res.scalars().first()
    if not v_run:
        raise HTTPException(status_code=404, detail="Verification run not found for this repair")
    return v_run
