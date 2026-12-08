from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.database.session import get_db
from backend.app.database.models import FailureDiagnosis, RepairProposal, TestExecution, Repository
from backend.app.schemas.common import RepairProposalResponse, RepairApprovalRequest
from backend.app.agents.repair import RepairAgent

router = APIRouter(tags=["Repair & Self-Healing"])

@router.post("/diagnoses/{diag_id}/propose-repair", response_model=RepairProposalResponse)
async def propose_repair(diag_id: str, db: AsyncSession = Depends(get_db)):
    diagnosis = await db.get(FailureDiagnosis, diag_id)
    if not diagnosis:
        raise HTTPException(status_code=404, detail="Diagnosis not found")

    execution = await db.get(TestExecution, diagnosis.execution_id)
    if not execution:
        raise HTTPException(status_code=404, detail="Execution not found")

    agent = RepairAgent()
    proposal = await agent.run(db, diagnosis, execution.workspace_path)
    await db.commit()
    await db.refresh(proposal)
    return proposal

@router.get("/repairs/{repair_id}", response_model=RepairProposalResponse)
async def get_repair_proposal(repair_id: str, db: AsyncSession = Depends(get_db)):
    proposal = await db.get(RepairProposal, repair_id)
    if not proposal:
        raise HTTPException(status_code=404, detail="Repair proposal not found")
    return proposal

@router.post("/repairs/{repair_id}/approve", response_model=RepairProposalResponse)
async def approve_repair_proposal(
    repair_id: str,
    payload: RepairApprovalRequest,
    db: AsyncSession = Depends(get_db)
):
    proposal = await db.get(RepairProposal, repair_id)
    if not proposal:
        raise HTTPException(status_code=404, detail="Repair proposal not found")

    if not payload.approved:
        proposal.status = "REJECTED"
        await db.commit()
        await db.refresh(proposal)
        return proposal

    # Fetch execution to get workspace path
    diagnosis = await db.get(FailureDiagnosis, proposal.diagnosis_id)
    if diagnosis:
        execution = await db.get(TestExecution, diagnosis.execution_id)
        if execution and payload.apply_to_workspace:
            RepairAgent.apply_patch_to_workspace(execution.workspace_path, proposal)

    proposal.status = "APPROVED"
    await db.commit()
    await db.refresh(proposal)
    return proposal
