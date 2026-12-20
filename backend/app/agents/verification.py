import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.agents.base import BaseAgent
from backend.app.agents.execution import TestExecutionAgent
from backend.app.database.models import (
    FailureDiagnosis,
    RepairProposal,
    Repository,
    TestExecution,
    TestResult,
    VerificationRun,
)


class VerificationAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Verification Agent",
            description="Compares the repaired test suite with its recorded pre-repair results."
        )

    async def run(
        self,
        session: AsyncSession,
        proposal: RepairProposal,
        repository: Repository,
        workspace_path: str
    ) -> VerificationRun:
        execution_agent = TestExecutionAgent()
        verification_exec = await execution_agent.run(
            session=session,
            repository=repository,
            run_type="verification",
            custom_workspace_path=workspace_path,
        )

        baseline_stmt = (
            select(TestExecution)
            .where(
                TestExecution.repository_id == repository.id,
                TestExecution.workspace_path == workspace_path,
                TestExecution.run_type != "verification",
                TestExecution.id != verification_exec.id,
            )
            .order_by(TestExecution.created_at.desc(), TestExecution.id.desc())
            .limit(1)
        )
        baseline_execution = (
            await session.execute(baseline_stmt)
        ).scalars().first()
        baseline_results = {}
        if baseline_execution:
            baseline_results = {
                result.test_name: result
                for result in (
                    await session.execute(
                        select(TestResult).where(
                            TestResult.execution_id == baseline_execution.id
                        )
                    )
                ).scalars().all()
            }
        post_results = {
            result.test_name: result
            for result in (
                await session.execute(
                    select(TestResult).where(
                        TestResult.execution_id == verification_exec.id
                    )
                )
            ).scalars().all()
        }

        diagnosis = (
            await session.execute(
                select(FailureDiagnosis).where(
                    FailureDiagnosis.id == proposal.diagnosis_id
                )
            )
        ).scalars().first()
        target_before = None
        target_after = None
        if diagnosis and diagnosis.test_result_id:
            original_result = await session.get(TestResult, diagnosis.test_result_id)
            if original_result:
                target_before = baseline_results.get(original_result.test_name)
                target_after = post_results.get(original_result.test_name)

        pre_repair_status = target_before.status if target_before else "UNKNOWN"
        post_repair_status = target_after.status if target_after else "UNKNOWN"
        regressions = [
            name for name, old_result in baseline_results.items()
            if old_result.status == "PASSED"
            and name in post_results
            and post_results[name].status in {"FAILED", "ERROR"}
        ]
        if baseline_execution:
            regressions.extend(
                name for name, old_result in baseline_results.items()
                if old_result.status == "PASSED" and name not in post_results
            )
        regression_detected = bool(regressions)

        if not baseline_execution or not target_before or not target_after:
            final_status = "INCONCLUSIVE"
            recommendation = (
                "A comparable pre-repair result for the diagnosed test was unavailable; "
                "verification cannot establish a before-and-after outcome."
            )
            regression_summary = "Comparison unavailable because baseline test evidence is incomplete."
        elif regression_detected:
            final_status = "INCONCLUSIVE"
            recommendation = "New regressions were detected relative to the pre-repair run."
            regression_summary = "Previously passing tests failed or were not collected: " + ", ".join(regressions)
        elif target_before.status in {"FAILED", "ERROR"} and target_after.status == "PASSED":
            final_status = "VERIFIED"
            recommendation = "The diagnosed test now passes and no baseline-passing tests regressed."
            regression_summary = "No regressions detected across the compared test suite."
        else:
            final_status = "UNSUCCESSFUL"
            recommendation = "The diagnosed failure did not transition from failing to passing."
            regression_summary = "No newly failing baseline-passing tests were detected."

        verification = VerificationRun(
            id=str(uuid.uuid4()),
            repair_proposal_id=proposal.id,
            execution_id=verification_exec.id,
            status=final_status,
            pre_repair_status=pre_repair_status,
            post_repair_status=post_repair_status,
            regression_detected=regression_detected,
            regression_summary=regression_summary,
            verification_evidence={
                "baseline_execution_id": baseline_execution.id if baseline_execution else None,
                "verification_execution_id": verification_exec.id,
                "target_test_name": target_after.test_name if target_after else None,
                "passed_tests": verification_exec.passed_tests,
                "failed_tests": verification_exec.failed_tests,
                "errored_tests": verification_exec.errored_tests,
                "duration_seconds": verification_exec.duration_seconds,
                "line_coverage_pct": verification_exec.line_coverage_pct,
                "branch_coverage_pct": verification_exec.branch_coverage_pct,
                "regressed_tests": regressions,
            },
            final_recommendation=recommendation,
        )
        session.add(verification)
        await self.log_audit(
            session,
            action="VERIFICATION_COMPLETED",
            repository_id=repository.id,
            details={
                "verification_status": final_status,
                "post_repair_passed": verification_exec.passed_tests,
                "post_repair_failed": verification_exec.failed_tests,
                "regression_detected": regression_detected,
            },
        )
        return verification
