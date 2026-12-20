import ast
import asyncio
import pytest
import os
import sys
import datetime
from pathlib import Path
from types import SimpleNamespace
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# Ensure project root is in sys.path
root_dir = Path(__file__).resolve().parent.parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from backend.app.config import settings
from backend.app.database.session import engine, init_db, AsyncSessionLocal
from backend.app.database.models import (
    Repository,
    TestCase as CaseRecord,
    TestPlan as PlanRecord,
    TestExecution,
    TestResult as ResultRecord,
    FailureDiagnosis,
    RepairProposal,
    Base,
)
from backend.app.security.sandbox import SecuritySandbox
from backend.app.llm.adapter import LLMAdapter
from backend.app.benchmarking.mutator import MutationEngine
from backend.app.benchmarking.metrics import BenchmarkMetrics
from backend.app.agents.planning import AIPlanningAgent
from backend.app.agents.generation import TestGenerationAgent as GenerationAgent
from backend.app.agents.execution import TestExecutionAgent as ExecutionAgent
from backend.app.agents.repair import RepairAgent
from backend.app.agents.repo_understanding import RepositoryUnderstandingAgent
from backend.app.agents.diagnosis import FailureDiagnosisAgent
from backend.app.rag.knowledge_graph import RepositoryKnowledgeGraph
from backend.app.api.repairs import approve_repair_proposal, propose_repair
from backend.app.api.repositories import import_git_repository
from backend.app.api.settings import get_settings
from backend.app.api.verification import verify_repair
from backend.app.api.pipeline import router as pipeline_router
from backend.app.database.session import get_db
from backend.app.orchestrator.state_machine import WorkflowOrchestrator, orchestrator
from backend.app.schemas.common import (
    PipelineRunRequest,
    RepairApprovalRequest,
    RepositoryImportGit,
)

@pytest.mark.asyncio
async def test_settings_report_custom_key_presence_without_exposing_key(monkeypatch):
    secret = "custom-provider-secret"
    monkeypatch.setattr(settings, "CUSTOM_API_KEY", secret)
    monkeypatch.setattr(settings, "CUSTOM_API_BASE", "https://provider.example/v1")
    monkeypatch.setattr(settings, "CUSTOM_MODEL", "test-model")

    response = await get_settings()

    assert response.has_custom_key is True
    assert response.custom_api_base == "https://provider.example/v1"
    assert response.custom_model == "test-model"
    assert secret not in response.model_dump_json()

@pytest.mark.asyncio
async def test_database_initialization():
    await init_db()
    async with AsyncSessionLocal() as session:
        assert session is not None

def test_security_sandbox_command_validation():
    valid, msg = SecuritySandbox.validate_command("pytest -v")
    assert valid is True

    invalid, msg = SecuritySandbox.validate_command("rm -rf /")
    assert invalid is False

    redacted = SecuritySandbox.redact_secrets("api_key='sk-1234567890abcdefghijklmnop'")
    assert "***REDACTED***" in redacted

def test_ast_mutator():
    code = "def check(x):\n    return x > 10\n"
    mutated, mut_list = MutationEngine.mutate_code(code)
    assert len(mut_list) > 0
    assert "<" in mutated

def test_benchmark_metrics_calculations():
    val_rate = BenchmarkMetrics.calculate_test_validity_rate(10, 10)
    assert val_rate == 100.0

    pass_rate = BenchmarkMetrics.calculate_execution_pass_rate(10, 8)
    assert pass_rate == 80.0

    repair_rate = BenchmarkMetrics.calculate_repair_success_rate(5, 4)
    assert repair_rate == 80.0

def test_junit_parser_preserves_status_trace_and_duration(tmp_path):
    report = tmp_path / "report.xml"
    report.write_text(
        '<testsuite><testcase classname="tests.test_sample" name="test_ok" time="0.25"/>'
        '<testcase classname="tests.test_sample" name="test_bad" time="0.5">'
        '<failure message="assertion">AssertionError: mismatch</failure></testcase>'
        '<testcase classname="tests.test_sample" name="test_skip" time="0">'
        '<skipped message="not supported"/></testcase></testsuite>',
        encoding="utf-8",
    )

    parsed = ExecutionAgent.parse_junit(report)

    assert parsed["tests.test_sample::test_ok"] == ("PASSED", "", 0.25, "test_ok")
    assert parsed["tests.test_sample::test_bad"] == (
        "FAILED", "AssertionError: mismatch", 0.5, "test_bad"
    )
    assert parsed["tests.test_sample::test_skip"][0] == "SKIPPED"

def test_test_environment_does_not_inherit_secrets(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "sensitive")
    monkeypatch.setenv("PATH", os.environ.get("PATH", ""))

    env = ExecutionAgent._test_environment(tmp_path)

    assert "OPENAI_API_KEY" not in env
    assert str(tmp_path) in env["PYTHONPATH"].split(os.pathsep)
    assert "PATH" in env

def test_repair_ast_guard_rejects_new_process_execution():
    original = "def calculate(value):\n    return value\n"
    proposed = "import subprocess\ndef calculate(value):\n    subprocess.run(value)\n"

    assert RepairAgent._ast_patch_is_safe(original, proposed, "code_fix") is False

def test_apply_patch_rejects_stale_workspace_code(tmp_path):
    original = "def calculate(value):\n    return value\n"
    target = tmp_path / "calculate.py"
    target.write_text("def calculate(value):\n    return value + 1\n", encoding="utf-8")
    proposal = SimpleNamespace(
        target_file="calculate.py",
        original_code=original,
        proposed_code="def calculate(value):\n    return max(0, value)\n",
        repair_category="code_fix",
        safety_checks_passed=True,
    )

    with pytest.raises(ValueError, match="changed after the proposal"):
        RepairAgent.apply_patch_to_workspace(str(tmp_path), proposal)

    assert target.read_text(encoding="utf-8") == "def calculate(value):\n    return value + 1\n"

def test_apply_patch_updates_matching_target_and_marks_applied(tmp_path):
    original = "def calculate(value):\n    return value\n"
    proposed = "def calculate(value):\n    return max(0, value)\n"
    target = tmp_path / "calculate.py"
    target.write_text(original, encoding="utf-8")
    proposal = SimpleNamespace(
        target_file="calculate.py",
        original_code=original,
        proposed_code=proposed,
        repair_category="code_fix",
        safety_checks_passed=True,
        status="AWAITING_APPROVAL",
    )

    assert RepairAgent.apply_patch_to_workspace(str(tmp_path), proposal) is True
    assert proposal.status == "APPLIED"
    assert target.read_text(encoding="utf-8") == proposed

@pytest.mark.asyncio
async def test_mock_repair_fallback_does_not_fabricate_a_patch():
    agent = RepairAgent()
    agent.llm = LLMAdapter(provider="mock")
    original = "def calculate(value):\n    return value\n"
    diagnosis = SimpleNamespace(
        root_cause="The result violates the documented boundary.",
        recommended_action="Apply the documented boundary.",
    )

    proposed, rationale = await agent._generate_patch(
        diagnosis, original, "app/service.py", "code_fix"
    )

    assert proposed == original
    assert "simulated fallback" in rationale

@pytest.mark.asyncio
async def test_unsafe_repair_approval_returns_conflict():
    proposal = SimpleNamespace(safety_checks_passed=False)

    class FakeSession:
        async def get(self, model, item_id):
            assert model is RepairProposal
            assert item_id == "repair-id"
            return proposal

    with pytest.raises(HTTPException) as exc_info:
        await approve_repair_proposal(
            "repair-id",
            RepairApprovalRequest(approved=True, apply_to_workspace=True),
            FakeSession(),
        )

    assert exc_info.value.status_code == 409
    assert "failed safety checks" in exc_info.value.detail

@pytest.mark.asyncio
async def test_applied_repair_keeps_applied_status(monkeypatch, tmp_path):
    proposal = SimpleNamespace(
        id="repair-id",
        diagnosis_id="diagnosis-id",
        safety_checks_passed=True,
        status="AWAITING_APPROVAL",
    )
    diagnosis = SimpleNamespace(execution_id="execution-id")
    execution = SimpleNamespace(workspace_path=str(tmp_path))

    class FakeSession:
        async def get(self, model, item_id):
            return {
                RepairProposal: proposal,
                FailureDiagnosis: diagnosis,
                TestExecution: execution,
            }[model]

        async def commit(self):
            pass

        async def refresh(self, instance):
            pass

    def apply_patch(workspace_path, repair_proposal):
        repair_proposal.status = "APPLIED"

    monkeypatch.setattr(RepairAgent, "apply_patch_to_workspace", apply_patch)
    result = await approve_repair_proposal(
        "repair-id",
        RepairApprovalRequest(approved=True, apply_to_workspace=True),
        FakeSession(),
    )

    assert result.status == "APPLIED"

@pytest.mark.asyncio
async def test_verification_rejects_unapplied_repair():
    proposal = SimpleNamespace(status="AWAITING_APPROVAL")

    class FakeSession:
        async def get(self, model, item_id):
            assert model is RepairProposal
            return proposal

    with pytest.raises(HTTPException) as exc_info:
        await verify_repair("repair-id", FakeSession())

    assert exc_info.value.status_code == 409
    assert "Only an applied repair" in exc_info.value.detail

@pytest.mark.asyncio
async def test_environment_failure_cannot_create_code_repair():
    diagnosis = SimpleNamespace(classification="environment_failure")

    class FakeSession:
        async def get(self, model, item_id):
            assert model is FailureDiagnosis
            return diagnosis

    with pytest.raises(HTTPException) as exc_info:
        await propose_repair("diagnosis-id", FakeSession())

    assert exc_info.value.status_code == 409
    assert "environment failure" in exc_info.value.detail

def test_full_pipeline_defaults_to_manual_repair_approval():
    assert PipelineRunRequest().auto_approve_repairs is False

def test_pipeline_route_passes_approval_setting(monkeypatch):
    repository = SimpleNamespace(id="repository-id")
    received = []

    class FakeSession:
        async def get(self, model, item_id):
            return repository

    async def fake_execute_full_pipeline(**kwargs):
        received.append(kwargs["auto_approve_repairs"])
        return {"status": "COMPLETED"}

    monkeypatch.setattr(
        orchestrator, "execute_full_pipeline", fake_execute_full_pipeline
    )
    app = FastAPI()
    app.include_router(pipeline_router, prefix="/api")
    app.dependency_overrides[get_db] = lambda: FakeSession()
    try:
        with TestClient(app) as client:
            explicit = client.post(
                "/api/repositories/repository-id/run-full-pipeline",
                json={"auto_approve_repairs": False},
            )
            defaulted = client.post(
                "/api/repositories/repository-id/run-full-pipeline"
            )
            opted_in = client.post(
                "/api/repositories/repository-id/run-full-pipeline",
                json={"auto_approve_repairs": True},
            )
    finally:
        app.dependency_overrides.clear()

    assert explicit.status_code == defaulted.status_code == opted_in.status_code == 200
    assert received == [False, False, True]

@pytest.mark.asyncio
async def test_orchestrator_blocks_unsafe_auto_repair(monkeypatch):
    class FixedAgent:
        def __init__(self, value):
            self.value = value

        async def run(self, *args, **kwargs):
            return self.value

    class FakeSession:
        async def commit(self):
            pass

    repository = SimpleNamespace(id="repository-id", status="")
    execution = SimpleNamespace(
        id="execution-id",
        workspace_path="workspace",
        failed_tests=1,
        errored_tests=0,
    )
    diagnosis = SimpleNamespace(
        classification="potential_application_defect"
    )
    proposal = SimpleNamespace(id="proposal-id", safety_checks_passed=False)
    runner = WorkflowOrchestrator()
    runner.agent_understanding = FixedAgent({})
    runner.agent_planning = FixedAgent(SimpleNamespace())
    runner.agent_generation = FixedAgent([])
    runner.agent_execution = FixedAgent(execution)
    runner.agent_diagnosis = FixedAgent([diagnosis])
    runner.agent_repair = FixedAgent(proposal)
    runner.agent_verification = FixedAgent(None)

    def reject_apply(*args, **kwargs):
        pytest.fail("Unsafe patch must not be applied")

    monkeypatch.setattr(RepairAgent, "apply_patch_to_workspace", reject_apply)
    result = await runner.execute_full_pipeline(
        FakeSession(), repository, auto_approve_repairs=True
    )

    assert result["status"] == "NEEDS_HUMAN_REVIEW"
    assert result["repair_blocked_reason"]

def test_generator_uses_docstring_oracle_for_behavioral_assertions():
    source_path = (
        Path(__file__).resolve().parent.parent
        / "sample_repos" / "fastapi_ecommerce"
        / "app" / "services" / "discount_service.py"
    )
    source = source_path.read_text(encoding="utf-8")
    scenario = {
        "id": "SCEN-02",
        "title": "Discount ceiling",
        "category": "boundary",
        "target_file": "app/services/discount_service.py",
        "target_functionality": "Discount ceiling enforcement",
    }

    name, code, valid, error = asyncio.run(
        GenerationAgent()._generate_test_code(scenario, source)
    )

    assert valid is True
    assert error == ""
    assert name in code
    assert "calculate_discount(subtotal=1001, customer_tier='VIP')" in code
    assert "assert result <= 100.0" in code

def test_generator_rejects_import_only_smoke_tests():
    scenario = {"target_symbol": "get_nearby_hospitals"}
    source_functions = [{"name": "get_nearby_hospitals"}]
    code = (
        "import importlib\n"
        "module = importlib.import_module('app.services.hospital_service')\n"
        "def test_hospital_service_imports():\n"
        "    assert module is not None\n"
    )

    assert GenerationAgent._is_behavioral_test(
        code, scenario, source_functions
    ) is False

def test_generator_rejects_api_route_existence_only():
    scenario = {"category": "api", "checks": [{"expect": "JSON payload schema"}]}
    code = (
        "def test_users_endpoint():\n"
        "    response = client.get('/users')\n"
        "    assert response.status_code == 200\n"
    )

    assert GenerationAgent._is_behavioral_test(code, scenario, []) is False

def test_generator_accepts_api_payload_assertion():
    scenario = {"category": "api", "checks": [{"expect": "JSON payload schema"}]}
    code = (
        "def test_users_endpoint():\n"
        "    response = client.get('/users')\n"
        "    assert response.json()['users'] == ['alice']\n"
    )

    assert GenerationAgent._is_behavioral_test(code, scenario, []) is True

def test_generator_accepts_target_function_assertion():
    scenario = {"target_symbol": "get_nearby_hospitals"}
    source_functions = [{"name": "get_nearby_hospitals"}]
    code = (
        "def test_hospital_service_returns_results():\n"
        "    result = service.get_nearby_hospitals('fever')\n"
        "    assert result is not None\n"
    )

    assert GenerationAgent._is_behavioral_test(
        code, scenario, source_functions
    ) is True

@pytest.mark.asyncio
async def test_generator_rejects_model_assertions_without_an_oracle():
    agent = GenerationAgent()

    async def generic_assertion(prompt, system_prompt, temperature=0.1):
        return (
            "def test_calculate():\n"
            "    result = module.calculate(1)\n"
            "    assert result is not None\n"
        )

    agent.generate_completion = generic_assertion
    scenario = {
        "id": "SCEN-03",
        "target_file": "app/service.py",
        "target_symbol": "calculate",
        "checks": [],
    }

    _, code, valid, error = await agent._generate_test_code(
        scenario,
        "def calculate(value):\n    return value\n",
    )

    assert valid is False
    assert code == ""
    assert "No contract-grounded" in error

def test_ast_understanding_extracts_prefixed_async_routes_and_calls():
    code = (
        "router = APIRouter(prefix='/api')\n"
        "@router.get('/users')\n"
        "async def get_users():\n"
        "    return load_users()\n"
        "def load_users():\n"
        "    return []\n"
    )
    graph = RepositoryKnowledgeGraph("repo")
    apis = []
    frameworks = set()

    summary = RepositoryUnderstandingAgent()._extract_python_ast(
        ast.parse(code), "app/routes.py", graph, apis, frameworks
    )

    assert summary["functions"][0]["name"] == "get_users"
    assert apis[0]["path"] == "/api/users"
    assert any(data.get("relation") == "calls" for _, _, data in graph.graph.edges(data=True))

def test_diagnosis_marks_single_failure_then_pass_as_flaky():
    execution = TestExecution(id="execution", repository_id="repository")
    failed_result = ResultRecord(
        id="result",
        execution_id=execution.id,
        test_name="tests.test_sample::test_flaky",
        status="FAILED",
        stack_trace="AssertionError: intermittent result",
    )

    diagnosis = asyncio.run(
        FailureDiagnosisAgent()._diagnose_failure(
            execution, failed_result, None, "", "PASSED"
        )
    )

    assert diagnosis.classification == "flaky_behavior"
    assert diagnosis.supporting_evidence["initial_status"] == "FAILED"
    assert diagnosis.supporting_evidence["rerun_status"] == "PASSED"

def test_mock_diagnosis_classifies_missing_dependency_as_environment_failure():
    execution = TestExecution(id="execution", repository_id="repository")
    result = ResultRecord(
        id="result",
        execution_id=execution.id,
        test_name="test_imports_service",
        status="FAILED",
        error_message="No module named 'geopy'",
        stack_trace="ModuleNotFoundError: No module named 'geopy'",
    )

    diagnosis = asyncio.run(
        FailureDiagnosisAgent()._diagnose_failure(execution, result, None, "")
    )

    assert diagnosis.classification == "environment_failure"
    assert "dependency" in diagnosis.root_cause

def test_frontend_test_plan_covers_semantics_and_declared_boundaries():
    agent = AIPlanningAgent()
    scenarios = agent._expand_inventory_plan(
        [{
            "name": "Page Login",
            "target_file": "src/Login.tsx",
            "category": "frontend_page",
            "page": "Login",
            "fields": [
                {
                    "name": "name",
                    "type": "text",
                    "constraints": {"required": True, "min_length": "3", "max_length": "8"},
                },
                {
                    "name": "email",
                    "type": "email",
                    "constraints": {"required": True, "pattern": "[^@]+@[^@]+"},
                },
                {
                    "name": "age",
                    "type": "number",
                    "constraints": {"min": "18", "max": "65"},
                },
            ],
        }],
        [],
    )
    titles = {scenario["title"] for scenario in scenarios}

    assert "Login field name rejects digits" in titles
    assert "Login field name rejects punctuation" in titles
    assert "Login field email rejects missing @" in titles
    assert "Login field email rejects missing domain" in titles
    assert "Login field email accepts a value matching its pattern" in titles
    assert "Login field name tests one below minimum length 3" in titles
    assert "Login field name tests exact maximum length 8" in titles
    assert "Login field age tests just below minimum 18" in titles
    assert "Login field age tests exact maximum 65" in titles
    assert "Login field email safely handles markup-like input" in titles

def test_api_functionality_is_not_duplicated_as_generic_scenarios():
    scenarios = AIPlanningAgent()._expand_inventory_plan(
        [{
            "name": "API GET /users",
            "target_file": "app/main.py",
            "category": "api",
        }],
        [{
            "method": "GET",
            "path": "/users",
            "file": "app/main.py",
        }],
    )

    assert len(scenarios) == 5
    assert all(scenario["target_functionality"] == "API GET /users" for scenario in scenarios)

@pytest.mark.asyncio
async def test_generation_is_idempotent_and_execution_uses_latest_plan(tmp_path):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        (tmp_path / "app").mkdir()
        (tmp_path / "app" / "main.py").write_text("", encoding="utf-8")
        now = datetime.datetime.now(datetime.timezone.utc)
        repo = Repository(
            id="dedup-repo",
            name="Dedup test repository",
            disk_path=str(tmp_path),
            primary_language="Python",
        )
        scenario = {
            "id": "SCEN-0001",
            "title": "Core behavior",
            "category": "functional",
            "target_functionality": "Core service",
            "target_file": "app/main.py",
        }
        old_plan = PlanRecord(
            id="old-plan",
            repository_id=repo.id,
            scenarios=[scenario],
            created_at=now - datetime.timedelta(minutes=1),
        )
        latest_plan = PlanRecord(
            id="latest-plan",
            repository_id=repo.id,
            scenarios=[scenario],
            created_at=now,
        )
        session.add_all([repo, old_plan, latest_plan])
        await session.commit()

        generator = GenerationAgent()
        old_cases = await generator.run(session, repo, old_plan)
        latest_cases = await generator.run(session, repo, latest_plan)
        repeated_cases = await generator.run(session, repo, latest_plan)
        assert latest_cases[0].is_approved is False
        legacy_duplicate = CaseRecord(
            id="legacy-duplicate",
            repository_id=repo.id,
            test_plan_id=latest_plan.id,
            name=latest_cases[0].name,
            category=latest_cases[0].category,
            target_functionality=latest_cases[0].target_functionality,
            target_file=latest_cases[0].target_file,
            generated_code=latest_cases[0].generated_code,
            file_path=latest_cases[0].file_path,
            created_at=now + datetime.timedelta(seconds=1),
        )
        session.add(legacy_duplicate)
        latest_cases[0].is_approved = True
        await session.flush()
        active_cases = await ExecutionAgent._load_approved_test_cases(
            session, repo.id
        )
        all_cases = (
            await session.execute(
                select(CaseRecord).where(CaseRecord.repository_id == repo.id)
            )
        ).scalars().all()

        assert len(old_cases) == 1
        assert len(latest_cases) == 1
        assert repeated_cases[0].id == latest_cases[0].id
        assert len(all_cases) == 3
        assert len(active_cases) == 1
        assert active_cases[0].file_path == latest_cases[0].file_path

    await engine.dispose()

@pytest.mark.asyncio
async def test_execution_invalidates_legacy_import_only_test(tmp_path):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        source_dir = tmp_path / "app"
        source_dir.mkdir()
        (source_dir / "main.py").write_text(
            "def calculate(value):\n    return value\n",
            encoding="utf-8",
        )
        repository = Repository(
            id="legacy-smoke-repo",
            name="Legacy smoke test repository",
            disk_path=str(tmp_path),
            primary_language="Python",
        )
        plan = PlanRecord(
            id="legacy-smoke-plan",
            repository_id=repository.id,
            scenarios=[],
        )
        case = CaseRecord(
            id="legacy-smoke-case",
            repository_id=repository.id,
            test_plan_id=plan.id,
            name="test_import_only",
            target_functionality="calculate",
            target_file="app/main.py",
            generated_code=(
                "import importlib\n"
                "module = importlib.import_module('app.main')\n"
                "def test_import_only():\n"
                "    assert module is not None\n"
            ),
            file_path="tests/generated/test_import_only.py",
            syntax_valid=True,
            is_approved=True,
        )
        session.add_all([repository, plan, case])
        await session.commit()

        stale_test_file = (
            tmp_path / "tests" / "generated" / "test_import_only.py"
        )
        stale_test_file.parent.mkdir(parents=True)
        stale_test_file.write_text(case.generated_code, encoding="utf-8")
        executable_cases = await ExecutionAgent._load_approved_test_cases(
            session, repository.id, repository.disk_path
        )
        await ExecutionAgent._remove_unselected_generated_tests(
            session, repository.id, tmp_path, executable_cases
        )

        assert executable_cases == []
        assert case.is_approved is False
        assert case.syntax_valid is False
        assert not stale_test_file.exists()

    await engine.dispose()

@pytest.mark.asyncio
async def test_execution_invalidates_legacy_import_only_test(tmp_path):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        source_dir = tmp_path / "app"
        source_dir.mkdir()
        (source_dir / "main.py").write_text(
            "def calculate(value):\n    return value\n",
            encoding="utf-8",
        )
        repository = Repository(
            id="legacy-smoke-repo",
            name="Legacy smoke test repository",
            disk_path=str(tmp_path),
            primary_language="Python",
        )
        plan = PlanRecord(
            id="legacy-smoke-plan",
            repository_id=repository.id,
            scenarios=[],
        )
        case = CaseRecord(
            id="legacy-smoke-case",
            repository_id=repository.id,
            test_plan_id=plan.id,
            name="test_import_only",
            target_functionality="calculate",
            target_file="app/main.py",
            generated_code=(
                "import importlib\n"
                "module = importlib.import_module('app.main')\n"
                "def test_import_only():\n"
                "    assert module is not None\n"
            ),
            file_path="tests/generated/test_import_only.py",
            syntax_valid=True,
            is_approved=True,
        )
        session.add_all([repository, plan, case])
        await session.commit()

        executable_cases = await ExecutionAgent._load_approved_test_cases(
            session, repository.id, repository.disk_path
        )

        assert executable_cases == []
        assert case.is_approved is False
        assert case.syntax_valid is False

    await engine.dispose()

@pytest.mark.asyncio
async def test_llm_deterministic_fallback():
    adapter = LLMAdapter(provider="mock")
    resp = await adapter.generate_completion("Generate a test plan for shopping cart", response_format_json=True)
    assert "scenarios" in resp
    assert adapter.last_call_metrics["output_path"] == "fallback"
    assert adapter.last_call_metrics["provider"] == "mock"
    assert adapter.last_call_metrics["prompt_tokens"] > 0

@pytest.mark.asyncio
async def test_git_import_clones_to_short_temp_path_then_moves_repository(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "REPOS_DIR", tmp_path / "repositories")
    commands = []

    def fake_run(command, **kwargs):
        commands.append(command)
        clone_dir = Path(command[-1])
        assert kwargs["timeout"] == 120
        if "-b" in command:
            clone_dir.mkdir(parents=True)
            (clone_dir / ".git").mkdir()
            return SimpleNamespace(returncode=1, stderr="branch not found")

        clone_dir.mkdir(parents=True)
        (clone_dir / ".git").mkdir()
        (clone_dir / "README.md").write_text("sample", encoding="utf-8")
        return SimpleNamespace(returncode=0, stderr="")

    class FakeSession:
        def add(self, repository):
            self.repository = repository

        async def commit(self):
            pass

        async def refresh(self, repository):
            pass

    monkeypatch.setattr("backend.app.api.repositories.subprocess.run", fake_run)

    response = await import_git_repository(
        RepositoryImportGit(
            name="sample-repository",
            git_url="https://github.com/example/sample.git",
            branch="main",
        ),
        FakeSession(),
    )

    assert len(commands) == 2
    assert "-b" in commands[0]
    assert "-b" not in commands[1]
    assert commands[0][1:4] == ["clone", "-c", "core.longpaths=true"]
    assert Path(commands[0][-1]).name == "repository"
    assert Path(commands[0][-1]).parent != settings.REPOS_DIR
    assert Path(response.disk_path, "README.md").read_text(encoding="utf-8") == "sample"
