import ast
import asyncio
import io
import pytest
import os
import stat
import site
import sys
import datetime
import zipfile
from pathlib import Path
from types import SimpleNamespace
from fastapi import FastAPI, HTTPException, UploadFile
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
    VerificationRun,
    Experiment,
    ExperimentMetric,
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
from backend.app.api.repositories import (
    delete_repository,
    import_git_repository,
    import_repository_pair,
    upload_repository_zip,
)
from backend.app.api.settings import get_settings
from backend.app.api.verification import download_verified_repair, verify_repair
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

def test_test_environment_can_exclude_global_user_site(tmp_path):
    env = ExecutionAgent._test_environment(tmp_path, include_user_site=False)

    assert env["PYTHONNOUSERSITE"] == "1"
    assert str(site.getusersitepackages()) not in env["PYTHONPATH"].split(os.pathsep)

def test_repository_environment_uses_short_windows_path(monkeypatch, tmp_path):
    if os.name != "nt":
        pytest.skip("Windows path-length protection only applies on Windows.")

    monkeypatch.setattr(settings, "WORKSPACES_DIR", tmp_path / ("w" * 140))
    local_app_data = tmp_path / "local"
    monkeypatch.setenv("LOCALAPPDATA", str(local_app_data))

    assert ExecutionAgent._repository_environment_root() == (
        local_app_data / "AUTONOMA" / "python-environments"
    ).resolve()

@pytest.mark.asyncio
async def test_repository_environment_installs_and_caches_requirements(
    monkeypatch, tmp_path
):
    workspace = tmp_path / "repository"
    workspace.mkdir()
    requirements = workspace / "requirements.txt"
    requirements.write_text("requests>=2.32\n", encoding="utf-8")
    monkeypatch.setattr(settings, "WORKSPACES_DIR", tmp_path / "workspaces")
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    commands = []

    async def run_command(command, cwd, env, description):
        commands.append(command)
        if description == "Creating repository Python environment":
            python_path = ExecutionAgent._venv_python_path(Path(command[-1]))
            python_path.parent.mkdir(parents=True, exist_ok=True)
            python_path.touch()

    monkeypatch.setattr(
        ExecutionAgent, "_run_dependency_command", staticmethod(run_command)
    )
    agent = ExecutionAgent()
    python_executable, uses_repository_environment = (
        await agent.prepare_repository_environment(workspace, "repo-id")
    )
    cached_python, uses_cached_environment = (
        await agent.prepare_repository_environment(workspace, "repo-id")
    )

    assert uses_repository_environment is True
    assert uses_cached_environment is True
    assert cached_python == python_executable
    assert len(commands) == 2
    assert "--requirement" in commands[1]
    assert str(requirements) in commands[1]
    assert "--only-binary=:all:" in commands[1]
    assert "blinker>=1.9,<2" in commands[1]
    assert "coverage>=7.4.4" in commands[1]
    assert "pytest>=8.1.0" in commands[1]

    (Path(python_executable).parent.parent / ".autonoma-ready").unlink()
    await agent.prepare_repository_environment(workspace, "repo-id")

    assert len(commands) == 3
    assert commands[2][1:3] == ["-m", "pip"]

@pytest.mark.asyncio
async def test_repository_environment_skips_unused_lazy_dependencies(
    monkeypatch, tmp_path
):
    workspace = tmp_path / "repository"
    workspace.mkdir()
    (workspace / "requirements.txt").write_text(
        "streamlit>=1.39\nscikit-learn>=1.4\n"
        "openai-whisper>=20231117\ntorch>=2.2\n",
        encoding="utf-8",
    )
    (workspace / "app.py").write_text(
        "import streamlit\nfrom sklearn.feature_extraction.text import TfidfVectorizer\n"
        "def transcribe():\n    import whisper\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(settings, "WORKSPACES_DIR", tmp_path / "workspaces")
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    commands = []

    async def run_command(command, cwd, env, description):
        commands.append(command)
        if description == "Creating repository Python environment":
            python_path = ExecutionAgent._venv_python_path(Path(command[-1]))
            python_path.parent.mkdir(parents=True, exist_ok=True)
            python_path.touch()

    monkeypatch.setattr(
        ExecutionAgent, "_run_dependency_command", staticmethod(run_command)
    )
    agent = ExecutionAgent()
    await agent.prepare_repository_environment(workspace, "repo-id")

    install_command = commands[1]
    filtered_requirements = Path(
        install_command[install_command.index("--requirement") + 1]
    ).read_text(encoding="utf-8")
    assert "streamlit>=1.39" in filtered_requirements
    assert "scikit-learn>=1.4" in filtered_requirements
    assert "openai-whisper" not in filtered_requirements
    assert "torch" not in filtered_requirements
    assert "openai-whisper" in agent.dependency_warnings[0]

@pytest.mark.asyncio
async def test_repository_environment_rejects_pip_options(monkeypatch, tmp_path):
    workspace = tmp_path / "repository"
    workspace.mkdir()
    (workspace / "requirements.txt").write_text(
        "-r another-requirements.txt\n", encoding="utf-8"
    )
    monkeypatch.setattr(settings, "WORKSPACES_DIR", tmp_path / "workspaces")
    monkeypatch.delenv("LOCALAPPDATA", raising=False)

    with pytest.raises(RuntimeError, match="pip option"):
        await ExecutionAgent().prepare_repository_environment(workspace, "repo-id")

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

def test_verified_patch_updates_only_matching_repository_source(tmp_path):
    repository = tmp_path / "repository"
    workspace = tmp_path / "workspace"
    repository.mkdir()
    workspace.mkdir()
    original = "def calculate(value):\n    return value\n"
    proposed = "def calculate(value):\n    return max(0, value)\n"
    (repository / "service.py").write_text(original, encoding="utf-8")
    (workspace / "service.py").write_text(proposed, encoding="utf-8")
    proposal = SimpleNamespace(
        target_file="service.py",
        original_code=original,
        proposed_code=proposed,
        repair_category="code_fix",
        safety_checks_passed=True,
    )

    changed_file = RepairAgent.promote_verified_patch(
        str(repository), str(workspace), proposal
    )

    assert changed_file == "service.py"
    assert (repository / "service.py").read_text(encoding="utf-8") == proposed

def test_verified_patch_does_not_overwrite_changed_repository_source(tmp_path):
    repository = tmp_path / "repository"
    workspace = tmp_path / "workspace"
    repository.mkdir()
    workspace.mkdir()
    original = "def calculate(value):\n    return value\n"
    proposed = "def calculate(value):\n    return max(0, value)\n"
    (repository / "service.py").write_text(original + "# changed\n", encoding="utf-8")
    (workspace / "service.py").write_text(proposed, encoding="utf-8")
    proposal = SimpleNamespace(
        target_file="service.py",
        original_code=original,
        proposed_code=proposed,
        repair_category="code_fix",
        safety_checks_passed=True,
    )

    with pytest.raises(ValueError, match="changed after the proposal"):
        RepairAgent.promote_verified_patch(str(repository), str(workspace), proposal)

    assert (repository / "service.py").read_text(encoding="utf-8") == original + "# changed\n"

def test_repair_target_requires_repository_evidence(tmp_path):
    with pytest.raises(ValueError, match="Could not identify a safe Python repair target"):
        RepairAgent._resolve_target_file(
            tmp_path,
            SimpleNamespace(supporting_evidence={}),
            None,
            None,
            "code_fix",
        )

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
async def test_verified_repair_reports_promoted_project_file(monkeypatch):
    proposal = SimpleNamespace(status="APPLIED", diagnosis_id="diagnosis-id")
    diagnosis = SimpleNamespace(execution_id="execution-id")
    execution = SimpleNamespace(workspace_path="workspace", repository_id="repo-id")
    repository = SimpleNamespace(disk_path="repository")
    verification = SimpleNamespace(
        status="VERIFIED",
        verification_evidence={},
        final_recommendation="Patch verified.",
    )

    class FakeSession:
        async def get(self, model, item_id):
            return {
                RepairProposal: proposal,
                FailureDiagnosis: diagnosis,
                TestExecution: execution,
                Repository: repository,
            }[model]

        async def commit(self):
            pass

        async def refresh(self, instance):
            pass

    async def verify(*args, **kwargs):
        return verification

    def promote(repository_path, workspace_path, repair_proposal):
        assert repository_path == "repository"
        assert workspace_path == "workspace"
        assert repair_proposal is proposal
        return "src/service.py"

    monkeypatch.setattr("backend.app.api.verification.VerificationAgent.run", verify)
    monkeypatch.setattr(RepairAgent, "promote_verified_patch", promote)

    result = await verify_repair("repair-id", FakeSession())

    assert result.verification_evidence["source_update"]["status"] == "updated"
    assert result.verification_evidence["source_update"]["files"] == ["src/service.py"]
    assert "src/service.py" in result.final_recommendation


@pytest.mark.asyncio
async def test_download_verified_repair_returns_promoted_source_file(tmp_path):
    repository_root = tmp_path / "repository"
    corrected_file = repository_root / "src" / "service.py"
    corrected_file.parent.mkdir(parents=True)
    corrected_file.write_text("def calculate():\n    return 42\n", encoding="utf-8")
    proposal = SimpleNamespace(id="repair-id", diagnosis_id="diagnosis-id")
    verification = SimpleNamespace(
        status="VERIFIED",
        verification_evidence={
            "source_update": {
                "status": "updated",
                "files": ["src/service.py"],
            },
        },
    )
    diagnosis = SimpleNamespace(execution_id="execution-id")
    execution = SimpleNamespace(repository_id="repository-id")
    repository = SimpleNamespace(disk_path=str(repository_root))

    class QueryResult:
        def scalars(self):
            return self

        def first(self):
            return verification

    class FakeSession:
        async def get(self, model, item_id):
            return {
                RepairProposal: proposal,
                FailureDiagnosis: diagnosis,
                TestExecution: execution,
                Repository: repository,
            }[model]

        async def execute(self, statement):
            return QueryResult()

    response = await download_verified_repair("repair-id", FakeSession())

    assert response.media_type == "application/zip"
    with zipfile.ZipFile(io.BytesIO(response.body)) as archive:
        assert archive.namelist() == ["src/service.py"]
        assert archive.read("src/service.py").decode("utf-8").replace(
            "\r\n", "\n"
        ) == "def calculate():\n    return 42\n"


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
async def test_orchestrator_explains_blocked_environment_repair():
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
        total_tests=1,
        passed_tests=0,
        failed_tests=0,
        skipped_tests=0,
        errored_tests=1,
    )
    diagnosis = SimpleNamespace(
        classification="environment_failure",
        root_cause="The test environment is missing requests.",
    )
    runner = WorkflowOrchestrator()
    runner.agent_understanding = FixedAgent({})
    runner.agent_planning = FixedAgent(SimpleNamespace())
    runner.agent_generation = FixedAgent([])
    runner.agent_execution = FixedAgent(execution)
    runner.agent_diagnosis = FixedAgent([diagnosis])

    result = await runner.execute_full_pipeline(FakeSession(), repository)

    assert result["status"] == "NEEDS_HUMAN_REVIEW"
    assert "missing requests" in result["repair_blocked_reason"]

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
        total_tests=1,
        passed_tests=0,
        failed_tests=1,
        skipped_tests=0,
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


@pytest.mark.asyncio
async def test_orchestrator_executes_generated_cases_without_manual_approval():
    generated_cases = [
        SimpleNamespace(is_approved=False, syntax_valid=True),
        SimpleNamespace(is_approved=True, syntax_valid=True),
    ]
    execution = SimpleNamespace(
        id="execution-id",
        workspace_path="workspace",
        total_tests=2,
        passed_tests=2,
        failed_tests=0,
        skipped_tests=0,
        errored_tests=0,
    )

    class FixedAgent:
        def __init__(self, value):
            self.value = value

        async def run(self, *args, **kwargs):
            return self.value

    class FakeExecutionAgent:
        selected_cases = None

        async def run(self, *args, **kwargs):
            self.selected_cases = kwargs["selected_test_cases"]
            return execution

    class FakeSession:
        async def commit(self):
            pass

    runner = WorkflowOrchestrator()
    runner.agent_understanding = FixedAgent({})
    runner.agent_planning = FixedAgent(SimpleNamespace())
    runner.agent_generation = FixedAgent(generated_cases)
    runner.agent_execution = FakeExecutionAgent()

    result = await runner.execute_full_pipeline(
        FakeSession(), SimpleNamespace(id="repository-id", status="")
    )

    assert runner.agent_execution.selected_cases is generated_cases
    assert result["test_summary"] == {
        "total": 2,
        "passed": 2,
        "failed": 0,
        "skipped": 0,
        "errored": 0,
    }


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
        (tmp_path / "tests").mkdir()
        (tmp_path / "tests" / "test_sample.py").write_text(
            "def test_sample_behavior():\n    assert 2 + 2 == 4\n",
            encoding="utf-8",
        )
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
        assert latest_cases[0].is_approved is True
        assert latest_cases[0].name == "test_sample_behavior"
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
            source_references=latest_cases[0].source_references,
            is_approved=True,
            created_at=now + datetime.timedelta(seconds=1),
        )
        session.add(legacy_duplicate)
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
        assert active_cases[0].file_path == "tests/test_sample.py"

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
async def test_mock_planning_uses_repository_inventory_instead_of_a_fixed_plan():
    analysis = SimpleNamespace(
        detected_functionalities=[{
            "name": "clean_transcript",
            "target_file": "modules/text_processing.py",
            "category": "function",
        }, {
            "name": "test_clean_transcript",
            "target_file": "tests/test_modules.py",
            "category": "function",
        }],
        detected_apis=[],
    )

    class FakeResult:
        def scalars(self):
            return SimpleNamespace(first=lambda: analysis)

    class FakeSession:
        def add(self, record):
            pass

        async def execute(self, statement):
            return FakeResult()

        async def flush(self):
            pass

    repository = SimpleNamespace(
        id="lecturemind-repo",
        name="LectureMind ASR",
        primary_language="Python",
        status="",
    )
    plan = await AIPlanningAgent().run(FakeSession(), repository)

    assert plan.scenarios
    assert all(
        scenario["target_file"] == "modules/text_processing.py"
        for scenario in plan.scenarios
    )
    assert all(
        "cart" not in scenario["target_functionality"].lower()
        and "discount" not in scenario["target_functionality"].lower()
        for scenario in plan.scenarios
    )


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


def _project_zip(files):
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zip_file:
        for path, content in files.items():
            zip_file.writestr(f"project/{path}", content)
    archive.seek(0)
    return UploadFile(filename="project.zip", file=archive)


@pytest.mark.asyncio
async def test_upload_zip_extracts_nested_project_and_rejects_corrupt_archive(monkeypatch, tmp_path):
    repositories_dir = tmp_path / "repositories"
    monkeypatch.setattr(settings, "REPOS_DIR", repositories_dir)
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path / "data")
    settings.DATA_DIR.mkdir(parents=True)

    class FakeSession:
        async def commit(self):
            pass

        async def refresh(self, repository):
            pass

        def add(self, repository):
            self.repository = repository

    session = FakeSession()
    repository = await upload_repository_zip(
        _project_zip({"src/app.py": "def answer():\n    return 42\n"}),
        "Sample project",
        "",
        session,
    )
    assert repository is session.repository
    assert Path(repository.disk_path, "src", "app.py").read_text(
        encoding="utf-8"
    ) == "def answer():\n    return 42\n"

    corrupt_archive = UploadFile(filename="broken.zip", file=io.BytesIO(b"not a zip"))
    with pytest.raises(HTTPException) as error:
        await upload_repository_zip(corrupt_archive, "Broken", "", FakeSession())

    assert error.value.status_code == 400
    assert len(list(repositories_dir.iterdir())) == 1


@pytest.mark.asyncio
async def test_paired_import_accepts_matching_zip_and_git_sources(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "REPOS_DIR", tmp_path / "repositories")

    def fake_run(command, **kwargs):
        clone_dir = Path(command[-1])
        (clone_dir / ".git").mkdir(parents=True)
        (clone_dir / "src").mkdir()
        (clone_dir / "README.md").write_text("Project", encoding="utf-8")
        (clone_dir / "src" / "main.py").write_text("print('same')", encoding="utf-8")
        return SimpleNamespace(returncode=0, stderr="")

    class FakeSession:
        repository = None

        def add(self, repository):
            self.repository = repository

        async def commit(self):
            pass

        async def refresh(self, repository):
            pass

    monkeypatch.setattr("backend.app.api.repositories.subprocess.run", fake_run)
    session = FakeSession()
    response = await import_repository_pair(
        _project_zip({"README.md": "Project", "src/main.py": "print('same')"}),
        "https://github.com/example/project",
        "project",
        "main",
        session,
    )

    assert session.repository is response
    assert response.source_type == "zip"
    assert response.source_url == "https://github.com/example/project"
    assert Path(response.disk_path, "src", "main.py").read_text(encoding="utf-8") == "print('same')"


@pytest.mark.asyncio
async def test_paired_import_rejects_different_projects_before_persisting(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "REPOS_DIR", tmp_path / "repositories")

    def fake_run(command, **kwargs):
        clone_dir = Path(command[-1])
        (clone_dir / ".git").mkdir(parents=True)
        (clone_dir / "src").mkdir()
        (clone_dir / "README.md").write_text("Project", encoding="utf-8")
        (clone_dir / "src" / "main.py").write_text("print('different')", encoding="utf-8")
        return SimpleNamespace(returncode=0, stderr="")

    class FakeSession:
        repository = None

        def add(self, repository):
            self.repository = repository

    monkeypatch.setattr("backend.app.api.repositories.subprocess.run", fake_run)
    session = FakeSession()
    with pytest.raises(HTTPException) as error:
        await import_repository_pair(
            _project_zip({"README.md": "Project", "src/main.py": "print('same')"}),
            "https://github.com/example/project",
            "project",
            "main",
            session,
        )

    assert error.value.status_code == 409
    assert "one project at a time" in error.value.detail
    assert session.repository is None
    assert not (tmp_path / "repositories").exists()


@pytest.mark.asyncio
async def test_delete_repository_removes_analysis_and_execution_history(monkeypatch, tmp_path):
    repository_root = tmp_path / "repositories"
    monkeypatch.setattr(settings, "REPOS_DIR", repository_root)
    disk_path = repository_root / "delete-test-repo"
    disk_path.mkdir(parents=True)
    (disk_path / "source.py").write_text("print('test')", encoding="utf-8")
    readonly_file = disk_path / ".git" / "objects" / "pack" / "readonly.idx"
    readonly_file.parent.mkdir(parents=True)
    readonly_file.write_text("index", encoding="utf-8")
    os.chmod(readonly_file, stat.S_IREAD)

    test_engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with test_engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(test_engine, expire_on_commit=False)

    async with session_factory() as session:
        repository = Repository(
            id="delete-test-repo",
            name="Delete test repository",
            disk_path=str(disk_path),
        )
        plan = PlanRecord(id="delete-plan", repository_id=repository.id)
        test_case = CaseRecord(
            id="delete-case",
            repository_id=repository.id,
            test_plan_id=plan.id,
            name="test_delete",
            generated_code="def test_delete(): pass",
        )
        execution = TestExecution(id="delete-execution", repository_id=repository.id)
        result = ResultRecord(
            id="delete-result",
            execution_id=execution.id,
            test_case_id=test_case.id,
            test_name="test_delete",
        )
        diagnosis = FailureDiagnosis(
            id="delete-diagnosis",
            execution_id=execution.id,
            test_result_id=result.id,
            classification="test_data_issue",
            root_cause="Missing test data",
        )
        proposal = RepairProposal(
            id="delete-proposal",
            diagnosis_id=diagnosis.id,
            target_file="source.py",
            unified_diff="",
            rationale="Test cleanup",
        )
        verification = VerificationRun(
            id="delete-verification",
            repair_proposal_id=proposal.id,
            execution_id=execution.id,
        )
        experiment = Experiment(
            id="delete-experiment",
            repository_id=repository.id,
            name="Delete test experiment",
            configuration="A",
        )
        metric = ExperimentMetric(
            id="delete-metric",
            experiment_id=experiment.id,
            metric_name="pass_rate",
            metric_value=100,
        )
        session.add_all([
            repository, plan, test_case, execution, result, diagnosis, proposal,
            verification, experiment, metric,
        ])
        await session.commit()

        result = await delete_repository(repository.id, session)

        assert result == {"repository_deleted": True, "storage_deleted": True}
        assert await session.get(Repository, repository.id) is None
        assert await session.get(FailureDiagnosis, diagnosis.id) is None
        assert await session.get(RepairProposal, proposal.id) is None
        assert await session.get(VerificationRun, verification.id) is None
        assert await session.get(Experiment, experiment.id) is None
        assert await session.get(ExperimentMetric, metric.id) is None
        assert not disk_path.exists()

    await test_engine.dispose()


@pytest.mark.asyncio
async def test_delete_repository_preserves_storage_outside_managed_directory(monkeypatch, tmp_path):
    repository_root = tmp_path / "repositories"
    external_path = tmp_path / "sample_repositories" / "shared-project"
    monkeypatch.setattr(settings, "REPOS_DIR", repository_root)
    external_path.mkdir(parents=True)
    (external_path / "source.py").write_text("print('shared')", encoding="utf-8")

    test_engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with test_engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(test_engine, expire_on_commit=False)

    async with session_factory() as session:
        repository = Repository(
            id="external-storage-repo",
            name="Shared source repository",
            disk_path=str(external_path),
        )
        session.add(repository)
        await session.commit()

        result = await delete_repository(repository.id, session)

        assert result == {"repository_deleted": True, "storage_deleted": False}
        assert await session.get(Repository, repository.id) is None
        assert (external_path / "source.py").exists()

    await test_engine.dispose()


@pytest.mark.asyncio
async def test_delete_repository_keeps_record_when_storage_cleanup_fails(monkeypatch, tmp_path):
    repository_root = tmp_path / "repositories"
    disk_path = repository_root / "locked-repo"
    monkeypatch.setattr(settings, "REPOS_DIR", repository_root)
    disk_path.mkdir(parents=True)

    test_engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with test_engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(test_engine, expire_on_commit=False)

    def fail_cleanup(path, **kwargs):
        raise PermissionError("repository is locked")

    monkeypatch.setattr("backend.app.api.repositories.shutil.rmtree", fail_cleanup)

    async with session_factory() as session:
        repository = Repository(
            id="locked-storage-repo",
            name="Locked repository",
            disk_path=str(disk_path),
        )
        session.add(repository)
        await session.commit()

        with pytest.raises(PermissionError, match="repository is locked"):
            await delete_repository(repository.id, session)

        assert await session.get(Repository, repository.id) is not None

    await test_engine.dispose()
