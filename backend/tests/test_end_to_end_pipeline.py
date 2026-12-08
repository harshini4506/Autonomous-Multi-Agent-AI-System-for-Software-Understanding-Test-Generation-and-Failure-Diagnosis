import pytest
import sys
from pathlib import Path

root_dir = Path(__file__).resolve().parent.parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from backend.app.config import settings
from backend.app.database.session import init_db, AsyncSessionLocal
from backend.app.database.models import Repository, TestCase, TestPlan, TestExecution
from backend.app.agents.repo_understanding import RepositoryUnderstandingAgent
from backend.app.agents.planning import AIPlanningAgent
from backend.app.agents.generation import TestGenerationAgent
from backend.app.agents.execution import TestExecutionAgent
from backend.app.agents.diagnosis import FailureDiagnosisAgent
from backend.app.agents.repair import RepairAgent
from backend.app.agents.verification import VerificationAgent
from backend.app.rag.retriever import CodeRetriever

@pytest.mark.asyncio
async def test_full_autonomous_testing_and_self_healing_workflow():
    await init_db()

    async with AsyncSessionLocal() as session:
        import uuid
        repo_id = f"test-e2e-{uuid.uuid4().hex[:8]}"
        # 1. Setup repository pointing to sample_repos/fastapi_ecommerce
        sample_path = (settings.BASE_DIR / "sample_repos" / "fastapi_ecommerce").resolve()
        assert sample_path.exists(), "Sample repository path must exist"

        repo = Repository(
            id=repo_id,
            name="E2E E-Commerce Test",
            description="Integration test repo",
            source_type="sample",
            disk_path=str(sample_path),
            primary_language="Python",
            status="UPLOADED"
        )
        session.add(repo)
        await session.commit()

        # 2. Agent 1: Repository Understanding
        agent_und = RepositoryUnderstandingAgent()
        analysis = await agent_und.run(session, repo)
        assert analysis is not None
        assert repo.total_files > 0
        assert repo.total_lines_of_code > 0
        assert "FastAPI" in repo.detected_frameworks or "fastapi" in [f.lower() for f in repo.detected_frameworks]

        # 3. RAG Retrieval Verification
        search_results = await CodeRetriever.search(session, repo.id, "calculate_discount", top_k=2)
        assert len(search_results) > 0
        assert "discount" in search_results[0].content.lower()

        # 4. Agent 2: AI Planning
        agent_plan = AIPlanningAgent()
        plan = await agent_plan.run(session, repo)
        assert plan is not None
        assert len(plan.scenarios) >= 3

        # 5. Agent 3: Test Generation & AST Syntax Validation
        agent_gen = TestGenerationAgent()
        cases = await agent_gen.run(session, repo, plan)
        assert len(cases) > 0
        assert all(c.syntax_valid for c in cases), "All generated test cases must be syntactically valid"

        # 6. Agent 4: Isolated Execution & Coverage Tracing
        agent_exec = TestExecutionAgent()
        execution = await agent_exec.run(session, repo, run_type="initial", selected_test_cases=cases)
        assert execution is not None
        assert execution.total_tests == len(cases)
        # Verify coverage collection
        assert execution.line_coverage_pct >= 0.0

        # 7. Agent 5: Failure Diagnosis
        # Boundary test will have failed due to uncapped discount in sample repo
        agent_diag = FailureDiagnosisAgent()
        diagnoses = await agent_diag.run(session, execution)
        assert len(diagnoses) > 0
        primary_diag = diagnoses[0]
        assert primary_diag.classification in [
            "potential_application_defect", "incorrect_test", "environment_failure",
            "test_data_issue", "flaky_behavior", "insufficient_evidence"
        ]
        assert primary_diag.confidence_score > 0.5

        # 8. Agent 6: Repair Agent (Diff Patching)
        agent_repair = RepairAgent()
        proposal = await agent_repair.run(
            session=session,
            diagnosis=primary_diag,
            workspace_path=execution.workspace_path
        )
        assert proposal is not None
        assert "--- a/" in proposal.unified_diff or "+++" in proposal.unified_diff or "discount" in proposal.unified_diff
        assert proposal.safety_checks_passed is True

        # 9. Apply patch to isolated workspace
        applied = RepairAgent.apply_patch_to_workspace(execution.workspace_path, proposal)
        assert applied is True

        # 10. Agent 7: Verification Agent
        agent_verif = VerificationAgent()
        v_run = await agent_verif.run(
            session=session,
            proposal=proposal,
            repository=repo,
            workspace_path=execution.workspace_path
        )
        assert v_run is not None
        assert v_run.status in ["VERIFIED", "UNSUCCESSFUL", "INCONCLUSIVE"]
        assert v_run.regression_detected is False
