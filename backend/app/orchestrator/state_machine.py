import asyncio
import logging
from enum import Enum
from typing import Dict, Any, Optional, Callable
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.database.models import Repository, TestPlan, TestExecution, FailureDiagnosis, RepairProposal, VerificationRun
from backend.app.agents.repo_understanding import RepositoryUnderstandingAgent
from backend.app.agents.planning import AIPlanningAgent
from backend.app.agents.generation import TestGenerationAgent
from backend.app.agents.execution import TestExecutionAgent
from backend.app.agents.diagnosis import FailureDiagnosisAgent
from backend.app.agents.repair import RepairAgent
from backend.app.agents.verification import VerificationAgent

logger = logging.getLogger("Orchestrator")

class WorkflowState(str, Enum):
    UPLOADED = "UPLOADED"
    ANALYZING = "ANALYZING"
    ANALYZED = "ANALYZED"
    PLANNING = "PLANNING"
    PLANNED = "PLANNED"
    GENERATING = "GENERATING"
    GENERATED = "GENERATED"
    VALIDATING = "VALIDATING"
    EXECUTING = "EXECUTING"
    DIAGNOSING = "DIAGNOSING"
    REPAIR_PROPOSED = "REPAIR_PROPOSED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    REEXECUTING = "REEXECUTING"
    VERIFYING = "VERIFYING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    NEEDS_HUMAN_REVIEW = "NEEDS_HUMAN_REVIEW"

class WorkflowOrchestrator:
    def __init__(self):
        self.active_jobs: Dict[str, asyncio.Task] = {}
        self.agent_understanding = RepositoryUnderstandingAgent()
        self.agent_planning = AIPlanningAgent()
        self.agent_generation = TestGenerationAgent()
        self.agent_execution = TestExecutionAgent()
        self.agent_diagnosis = FailureDiagnosisAgent()
        self.agent_repair = RepairAgent()
        self.agent_verification = VerificationAgent()

    async def execute_full_pipeline(
        self,
        session: AsyncSession,
        repository: Repository,
        auto_approve_repairs: bool = False,
        progress_callback: Optional[Callable[[str, str], Any]] = None
    ) -> Dict[str, Any]:
        """
        Executes the entire autonomous multi-agent pipeline sequentially:
        Understanding -> Planning -> Generation -> Execution -> Diagnosis -> Repair -> Verification
        """
        repo_id = repository.id
        results = {
            "repository_id": repo_id,
            "status": "COMPLETED",
            "stages_completed": []
        }

        async def update_stage(state: WorkflowState, message: str):
            repository.status = state.value
            await session.commit()
            if progress_callback:
                progress_callback(state.value, message)
            logger.info(f"Pipeline [{repo_id}] -> {state.value}: {message}")

        try:
            # 1. Understanding
            await update_stage(WorkflowState.ANALYZING, "Analyzing repository architecture and AST")
            analysis = await self.agent_understanding.run(session, repository)
            results["stages_completed"].append("ANALYSIS")

            # 2. Planning
            await update_stage(WorkflowState.PLANNING, "Formulating AI test plan & requirements")
            plan = await self.agent_planning.run(session, repository)
            results["stages_completed"].append("PLANNING")

            # 3. Generation & Syntax Validation
            await update_stage(WorkflowState.GENERATING, "Generating executable pytest test suites")
            test_cases = await self.agent_generation.run(session, repository, plan)
            results["stages_completed"].append("GENERATION")

            # 4. Isolated Execution
            await update_stage(WorkflowState.EXECUTING, "Executing test suite with coverage tracing")
            execution = await self.agent_execution.run(
                session,
                repository,
                selected_test_cases=test_cases,
            )
            results["stages_completed"].append("EXECUTION")
            results["initial_execution_id"] = execution.id
            results["test_summary"] = {
                "total": execution.total_tests,
                "passed": execution.passed_tests,
                "failed": execution.failed_tests,
                "skipped": execution.skipped_tests,
                "errored": execution.errored_tests,
            }

            # 5. Diagnosis & Repair (if any test failed)
            if execution.failed_tests > 0 or execution.errored_tests > 0:
                await update_stage(WorkflowState.DIAGNOSING, "Classifying failures and pinpointing root causes")
                diagnoses = await self.agent_diagnosis.run(session, execution)
                results["stages_completed"].append("DIAGNOSIS")

                repairable_diagnoses = [
                    diagnosis for diagnosis in diagnoses
                    if diagnosis.classification not in {
                        "environment_failure",
                        "flaky_behavior",
                        "insufficient_evidence",
                    }
                ]
                if not repairable_diagnoses:
                    diagnosis_details = []
                    for diagnosis in diagnoses:
                        root_cause = " ".join(
                            str(getattr(diagnosis, "root_cause", "")).split()
                        )
                        if root_cause and root_cause not in diagnosis_details:
                            diagnosis_details.append(root_cause[:300])

                    await update_stage(
                        WorkflowState.NEEDS_HUMAN_REVIEW,
                        "Failure evidence does not justify an automatic source-code repair",
                    )
                    results["status"] = "NEEDS_HUMAN_REVIEW"
                    results["repair_blocked_reason"] = (
                        "No automatic source-code repair was made because failures "
                        "were environmental, flaky, or lacked sufficient evidence."
                    )
                    if diagnosis_details:
                        results["repair_blocked_reason"] += (
                            " Diagnosis details: "
                            + "; ".join(diagnosis_details[:3])
                        )
                    return results

                if repairable_diagnoses:
                    primary_diag = repairable_diagnoses[0]
                    await update_stage(WorkflowState.REPAIR_PROPOSED, "Synthesizing minimal repair patch diff")
                    proposal = await self.agent_repair.run(
                        session=session,
                        diagnosis=primary_diag,
                        workspace_path=execution.workspace_path
                    )
                    results["stages_completed"].append("REPAIR")
                    results["repair_proposal_id"] = proposal.id

                    if auto_approve_repairs:
                        if not proposal.safety_checks_passed:
                            await update_stage(
                                WorkflowState.NEEDS_HUMAN_REVIEW,
                                "Repair was not applied because its safety checks failed",
                            )
                            results["status"] = "NEEDS_HUMAN_REVIEW"
                            results["repair_blocked_reason"] = (
                                "No safe patch was produced; configure a working LLM provider "
                                "or review the failure manually."
                            )
                            return results

                        await update_stage(WorkflowState.REEXECUTING, "Applying patch to isolated workspace")
                        RepairAgent.apply_patch_to_workspace(execution.workspace_path, proposal)

                        await update_stage(WorkflowState.VERIFYING, "Verifying repair against regression suite")
                        v_run = await self.agent_verification.run(
                            session=session,
                            proposal=proposal,
                            repository=repository,
                            workspace_path=execution.workspace_path
                        )
                        results["stages_completed"].append("VERIFICATION")
                        results["verification_status"] = v_run.status
                    else:
                        if not proposal.safety_checks_passed:
                            await update_stage(
                                WorkflowState.NEEDS_HUMAN_REVIEW,
                                "Repair proposal failed safety checks and cannot be approved",
                            )
                            results["status"] = "NEEDS_HUMAN_REVIEW"
                            results["repair_blocked_reason"] = (
                                "No safe patch was produced; configure a working LLM provider "
                                "or review the failure manually."
                            )
                            return results

                        await update_stage(WorkflowState.AWAITING_APPROVAL, "Repair proposed and awaiting human review")
                        results["status"] = "AWAITING_APPROVAL"
                        return results
            
            await update_stage(WorkflowState.COMPLETED, "Autonomous multi-agent testing workflow completed successfully")
            results["status"] = "COMPLETED"
            return results

        except asyncio.CancelledError:
            await update_stage(WorkflowState.CANCELLED, "Pipeline execution was cancelled by user")
            results["status"] = "CANCELLED"
            return results
        except Exception as e:
            logger.exception(f"Pipeline error: {str(e)}")
            await update_stage(WorkflowState.FAILED, f"Pipeline error: {str(e)}")
            results["status"] = "FAILED"
            results["error"] = str(e)
            return results

orchestrator = WorkflowOrchestrator()
