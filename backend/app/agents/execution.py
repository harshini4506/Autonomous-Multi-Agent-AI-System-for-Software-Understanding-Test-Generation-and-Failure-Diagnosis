import os
import sys
import json
import time
import uuid
import shutil
import asyncio
from pathlib import Path
from typing import List, Dict, Any, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.agents.base import BaseAgent
from backend.app.config import settings
from backend.app.database.models import Repository, TestCase, TestExecution, TestPlan, TestResult
from backend.app.security.sandbox import SecuritySandbox

class TestExecutionAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Test Execution Agent",
            description="Executes tests in an isolated workspace with coverage collection, timeouts, log capture, and structured status reporting."
        )

    async def run(
        self,
        session: AsyncSession,
        repository: Repository,
        run_type: str = "initial",
        selected_test_cases: Optional[List[TestCase]] = None,
        custom_workspace_path: Optional[str] = None
    ) -> TestExecution:
        # 1. Prepare disposable isolated workspace
        workspace_id = f"exec_{uuid.uuid4().hex[:10]}"
        if custom_workspace_path and Path(custom_workspace_path).exists():
            workspace_dir = Path(custom_workspace_path).resolve()
        else:
            workspace_dir = SecuritySandbox.create_isolated_workspace(
                Path(repository.disk_path), workspace_id
            )

        # 2. Write generated tests into workspace
        if selected_test_cases is None:
            selected_test_cases = await self._load_approved_test_cases(
                session, repository.id
            )

        test_dir = workspace_dir / "tests"
        test_dir.mkdir(parents=True, exist_ok=True)
        # Create __init__.py if missing
        if not (test_dir / "__init__.py").exists():
            (test_dir / "__init__.py").write_text("", encoding="utf-8")

        test_file_paths = []
        for tc in selected_test_cases:
            target_path = workspace_dir / tc.file_path
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_text(tc.generated_code, encoding="utf-8")
            test_file_paths.append(str(target_path))

        # 3. Create Execution Record
        execution = TestExecution(
            id=str(uuid.uuid4()),
            repository_id=repository.id,
            run_type=run_type,
            status="RUNNING",
            workspace_path=str(workspace_dir),
            total_tests=len(selected_test_cases)
        )
        session.add(execution)
        await session.flush()

        # 4. Execute via Python subprocess with coverage and timeout
        python_exe = sys.executable  # Use the current active Python / venv
        cmd = [
            python_exe,
            "-m", "coverage", "run",
            "-m", "pytest",
            "tests",
            "-v",
            "--tb=short"
        ]

        start_time = time.time()
        stdout_text = ""
        stderr_text = ""
        exit_code = 0

        # Set PYTHONPATH to include workspace root so imports work
        env = os.environ.copy()
        env["PYTHONPATH"] = f"{str(workspace_dir)}{os.pathsep}{env.get('PYTHONPATH', '')}"

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=str(workspace_dir),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env
            )

            try:
                out_bytes, err_bytes = await asyncio.wait_for(
                    proc.communicate(),
                    timeout=float(settings.TEST_TIMEOUT_SECONDS)
                )
                stdout_text = out_bytes.decode("utf-8", errors="replace")
                stderr_text = err_bytes.decode("utf-8", errors="replace")
                exit_code = proc.returncode or 0
            except asyncio.TimeoutError:
                proc.kill()
                stderr_text += f"\n[Execution Timed Out after {settings.TEST_TIMEOUT_SECONDS}s]"
                exit_code = 124

        except Exception as e:
            stderr_text += f"\nSubprocess execution failed: {str(e)}"
            exit_code = 1

        duration = time.time() - start_time

        # 5. Extract Coverage Data
        line_cov = 0.0
        branch_cov = 0.0
        cov_details = {}
        try:
            cov_cmd = [python_exe, "-m", "coverage", "json", "-o", "coverage.json"]
            cov_proc = await asyncio.create_subprocess_exec(*cov_cmd, cwd=str(workspace_dir))
            await cov_proc.communicate()
            cov_file = workspace_dir / "coverage.json"
            if cov_file.exists():
                cov_data = json.loads(cov_file.read_text(encoding="utf-8"))
                totals = cov_data.get("totals", {})
                line_cov = round(float(totals.get("percent_covered", 0.0)), 2)
                branch_cov = round(float(totals.get("covered_branches", 0.0) / max(1, totals.get("num_branches", 1)) * 100), 2)
                cov_details = totals
        except Exception:
            pass

        # 6. Parse individual test results from stdout
        passed_count = 0
        failed_count = 0
        skipped_count = 0
        errored_count = 0

        combined_logs = f"STDOUT:\n{stdout_text}\n\nSTDERR:\n{stderr_text}"
        sanitized_logs = SecuritySandbox.redact_secrets(combined_logs)

        # Parse test outcomes for each test case
        for tc in selected_test_cases:
            tc_status = "PASSED"
            stack_trace = ""
            error_msg = ""

            for line in stdout_text.splitlines():
                if tc.name in line:
                    if "FAILED" in line:
                        tc_status = "FAILED"
                        failed_count += 1
                        stack_trace = self._extract_stack_trace(stdout_text, tc.name)
                        error_msg = "Assertion failed during test execution"
                        break
                    elif "ERROR" in line:
                        tc_status = "ERROR"
                        errored_count += 1
                        stack_trace = self._extract_stack_trace(stdout_text, tc.name)
                        error_msg = "Runtime error or import exception occurred"
                        break
                    elif "SKIPPED" in line:
                        tc_status = "SKIPPED"
                        skipped_count += 1
                        break

            if tc_status == "PASSED":
                passed_count += 1

            result_item = TestResult(
                id=str(uuid.uuid4()),
                execution_id=execution.id,
                test_case_id=tc.id,
                test_name=tc.name,
                status=tc_status,
                duration_seconds=round(duration / max(1, len(selected_test_cases)), 3),
                stack_trace=stack_trace,
                stdout=stdout_text[:2000],
                stderr=stderr_text[:2000],
                error_message=error_msg
            )
            session.add(result_item)

        # 7. Finalize Execution
        execution.status = "PASSED" if failed_count == 0 and errored_count == 0 else "FAILED"
        execution.duration_seconds = round(duration, 3)
        execution.passed_tests = passed_count
        execution.failed_tests = failed_count
        execution.skipped_tests = skipped_count
        execution.errored_tests = errored_count
        execution.line_coverage_pct = line_cov
        execution.branch_coverage_pct = branch_cov
        execution.raw_logs = sanitized_logs
        execution.coverage_details = cov_details
        execution.exit_code = exit_code

        repository.status = "EXECUTED"

        await self.log_audit(
            session,
            action="TEST_EXECUTION_COMPLETED",
            repository_id=repository.id,
            details={
                "execution_id": execution.id,
                "passed": passed_count,
                "failed": failed_count,
                "duration": execution.duration_seconds,
                "line_coverage": line_cov
            }
        )

        return execution

    @staticmethod
    async def _load_approved_test_cases(
        session: AsyncSession,
        repository_id: str,
    ) -> List[TestCase]:
        latest_plan_stmt = (
            select(TestPlan.id)
            .where(TestPlan.repository_id == repository_id)
            .order_by(TestPlan.created_at.desc(), TestPlan.id.desc())
            .limit(1)
        )
        latest_plan_result = await session.execute(latest_plan_stmt)
        latest_plan_id = latest_plan_result.scalar_one_or_none()

        statement = select(TestCase).where(
            TestCase.repository_id == repository_id,
            TestCase.is_approved.is_(True),
        )
        if latest_plan_id is None:
            statement = statement.where(TestCase.test_plan_id.is_(None))
        else:
            statement = statement.where(TestCase.test_plan_id == latest_plan_id)

        statement = statement.order_by(TestCase.created_at.desc(), TestCase.id.desc())
        result = await session.execute(statement)
        unique_cases: List[TestCase] = []
        seen_paths = set()
        for case in result.scalars().all():
            path = case.file_path or case.id
            if path in seen_paths:
                continue
            seen_paths.add(path)
            unique_cases.append(case)
        return unique_cases

    def _extract_stack_trace(self, logs: str, test_name: str) -> str:
        lines = logs.splitlines()
        trace_lines = []
        capturing = False
        for line in lines:
            if "FAILURES" in line or test_name in line or "AssertionError" in line:
                capturing = True
            if capturing:
                trace_lines.append(line)
                if len(trace_lines) > 25:
                    break
        return "\n".join(trace_lines) if trace_lines else logs[:1000]
