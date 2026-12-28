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
    if diagnosis.classification in {
        "environment_failure",
        "flaky_behavior",
        "insufficient_evidence",
    }:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Cannot generate an application repair for a "
                f"{diagnosis.classification.replace('_', ' ')} diagnosis."
            ),
        )

    execution = await db.get(TestExecution, diagnosis.execution_id)
    if not execution:
        raise HTTPException(status_code=404, detail="Execution not found")

    agent = RepairAgent()
    try:
        proposal = await agent.run(db, diagnosis, execution.workspace_path)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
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

    if payload.apply_to_workspace and not proposal.safety_checks_passed:
        raise HTTPException(
            status_code=409,
            detail="This repair proposal failed safety checks and cannot be applied.",
        )

    if payload.apply_to_workspace:
        diagnosis = await db.get(FailureDiagnosis, proposal.diagnosis_id)
        if not diagnosis:
            raise HTTPException(status_code=404, detail="Diagnosis not found")

        execution = await db.get(TestExecution, diagnosis.execution_id)
        if not execution:
            raise HTTPException(status_code=404, detail="Execution not found")

        try:
            RepairAgent.apply_patch_to_workspace(execution.workspace_path, proposal)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    proposal.status = "APPLIED" if payload.apply_to_workspace else "APPROVED"
    await db.commit()
    await db.refresh(proposal)
    return proposal
