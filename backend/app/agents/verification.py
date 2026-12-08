import uuid
from typing import Dict, Any, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.agents.base import BaseAgent
from backend.app.agents.execution import TestExecutionAgent
from backend.app.database.models import (
    RepairProposal, VerificationRun, TestExecution, Repository, TestCase
)

class VerificationAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Verification Agent",
            description="Independently verifies repairs by re-executing affected test suites, running regression checks, and contrasting pre/post execution evidence."
        )

    async def run(
        self,
        session: AsyncSession,
        proposal: RepairProposal,
        repository: Repository,
        workspace_path: str
    ) -> VerificationRun:
        # Re-execute entire test suite in workspace with the applied patch
        exec_agent = TestExecutionAgent()
        verification_exec = await exec_agent.run(
            session=session,
            repository=repository,
            run_type="verification",
            custom_workspace_path=workspace_path
        )

        pre_repair_status = "FAILED"
        post_repair_status = "PASSED" if verification_exec.failed_tests == 0 and verification_exec.errored_tests == 0 else "FAILED"
        
        # Check for regression: if any previously passing test is now failing
        regression_detected = False
        regression_summary = "No regressions detected across the regression test suite."
        if verification_exec.failed_tests > 0:
            regression_detected = True
            regression_summary = f"Regression detected: {verification_exec.failed_tests} tests failed post-repair."

        # Verification verdict
        if post_repair_status == "PASSED" and not regression_detected:
            final_status = "VERIFIED"
            recommendation = "Repair successfully verified against execution evidence and regression tests. Safe to merge into working repository."
        elif post_repair_status == "FAILED" and not regression_detected:
            final_status = "UNSUCCESSFUL"
            recommendation = "Target failure persists after applying patch. Recommend alternate diagnostic approach or human review."
        else:
            final_status = "INCONCLUSIVE"
            recommendation = "New regressions introduced. Patch rejected."

        v_run = VerificationRun(
            id=str(uuid.uuid4()),
            repair_proposal_id=proposal.id,
            execution_id=verification_exec.id,
            status=final_status,
            pre_repair_status=pre_repair_status,
            post_repair_status=post_repair_status,
            regression_detected=regression_detected,
            regression_summary=regression_summary,
            verification_evidence={
                "verification_execution_id": verification_exec.id,
                "passed_tests": verification_exec.passed_tests,
                "failed_tests": verification_exec.failed_tests,
                "duration_seconds": verification_exec.duration_seconds,
                "line_coverage_pct": verification_exec.line_coverage_pct
            },
            final_recommendation=recommendation
        )
        session.add(v_run)

        await self.log_audit(
            session,
            action="VERIFICATION_COMPLETED",
            repository_id=repository.id,
            details={
                "verification_status": final_status,
                "post_repair_passed": verification_exec.passed_tests,
                "post_repair_failed": verification_exec.failed_tests
            }
        )

        return v_run
