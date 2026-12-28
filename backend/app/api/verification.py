import io
import zipfile
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.database.session import get_db
from backend.app.database.models import (
    RepairProposal,
    VerificationRun,
    FailureDiagnosis,
    TestExecution,
    Repository,
)
from backend.app.schemas.common import VerificationRunResponse
from backend.app.agents.verification import VerificationAgent
from backend.app.agents.repair import RepairAgent
from backend.app.security.sandbox import SecuritySandbox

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
    if v_run.status == "VERIFIED":
        try:
            changed_file = RepairAgent.promote_verified_patch(
                repository.disk_path,
                execution.workspace_path,
                proposal,
            )
        except (OSError, ValueError) as exc:
            source_update = {
                "status": "not_updated",
                "files": [],
                "message": str(exc),
            }
            v_run.final_recommendation += (
                " The isolated workspace passed, but the imported project was not "
                f"updated: {exc}"
            )
        else:
            source_update = {
                "status": "updated",
                "files": [changed_file],
                "message": "The approved and verified patch was written to the imported project.",
            }
            v_run.final_recommendation += (
                f" Updated the imported project file: {changed_file}."
            )
        v_run.verification_evidence = {
            **(v_run.verification_evidence or {}),
            "source_update": source_update,
        }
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


@router.get("/repairs/{repair_id}/download")
async def download_verified_repair(repair_id: str, db: AsyncSession = Depends(get_db)):
    proposal = await db.get(RepairProposal, repair_id)
    if not proposal:
        raise HTTPException(status_code=404, detail="Repair proposal not found")

    verification_stmt = (
        select(VerificationRun)
        .where(VerificationRun.repair_proposal_id == repair_id)
        .order_by(VerificationRun.created_at.desc())
    )
    verification = (await db.execute(verification_stmt)).scalars().first()
    source_update = (
        verification.verification_evidence or {}
    ).get("source_update", {}) if verification else {}
    if (
        not verification
        or verification.status != "VERIFIED"
        or source_update.get("status") != "updated"
    ):
        raise HTTPException(
            status_code=409,
            detail="Only verified repairs promoted to the imported project can be downloaded.",
        )

    diagnosis = await db.get(FailureDiagnosis, proposal.diagnosis_id)
    execution = await db.get(TestExecution, diagnosis.execution_id) if diagnosis else None
    repository = (
        await db.get(Repository, execution.repository_id) if execution else None
    )
    if not repository:
        raise HTTPException(status_code=404, detail="Repository not found")

    repository_root = Path(repository.disk_path).resolve()
    updated_files = source_update.get("files", [])
    if not isinstance(updated_files, list) or not updated_files:
        raise HTTPException(
            status_code=409, detail="The verified repair has no updated source files."
        )

    archive_buffer = io.BytesIO()
    with zipfile.ZipFile(archive_buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
        for relative_path in updated_files:
            if not isinstance(relative_path, str):
                raise HTTPException(
                    status_code=409, detail="The repair contains an invalid file path."
                )
            target_path = (repository_root / relative_path).resolve()
            if (
                not SecuritySandbox.is_safe_subpath(repository_root, target_path)
                or not target_path.is_file()
            ):
                raise HTTPException(
                    status_code=409,
                    detail="A verified repair file is missing or outside the repository.",
                )
            archive.write(target_path, arcname=target_path.relative_to(repository_root))

    return Response(
        content=archive_buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="autonoma-corrected-files.zip"'},
    )
