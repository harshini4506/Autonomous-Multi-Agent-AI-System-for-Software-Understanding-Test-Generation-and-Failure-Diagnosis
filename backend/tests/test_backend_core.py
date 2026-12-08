import pytest
import os
import sys
from pathlib import Path

# Ensure project root is in sys.path
root_dir = Path(__file__).resolve().parent.parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from backend.app.config import settings
from backend.app.database.session import engine, init_db, AsyncSessionLocal
from backend.app.database.models import Repository, Base
from backend.app.security.sandbox import SecuritySandbox
from backend.app.llm.adapter import LLMAdapter
from backend.app.benchmarking.mutator import MutationEngine
from backend.app.benchmarking.metrics import BenchmarkMetrics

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

@pytest.mark.asyncio
async def test_llm_deterministic_fallback():
    adapter = LLMAdapter(provider="mock")
    resp = await adapter.generate_completion("Generate a test plan for shopping cart", response_format_json=True)
    assert "scenarios" in resp
