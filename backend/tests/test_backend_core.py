import pytest
import os
import sys
import datetime
from pathlib import Path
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
    Base,
)
from backend.app.security.sandbox import SecuritySandbox
from backend.app.llm.adapter import LLMAdapter
from backend.app.benchmarking.mutator import MutationEngine
from backend.app.benchmarking.metrics import BenchmarkMetrics
from backend.app.agents.planning import AIPlanningAgent
from backend.app.agents.generation import TestGenerationAgent as GenerationAgent
from backend.app.agents.execution import TestExecutionAgent as ExecutionAgent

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
async def test_generation_is_idempotent_and_execution_uses_latest_plan():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        now = datetime.datetime.now(datetime.timezone.utc)
        repo = Repository(
            id="dedup-repo",
            name="Dedup test repository",
            disk_path=".",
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
async def test_llm_deterministic_fallback():
    adapter = LLMAdapter(provider="mock")
    resp = await adapter.generate_completion("Generate a test plan for shopping cart", response_format_json=True)
    assert "scenarios" in resp
