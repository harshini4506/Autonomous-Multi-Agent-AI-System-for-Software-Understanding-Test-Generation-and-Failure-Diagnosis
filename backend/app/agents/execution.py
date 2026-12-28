import asyncio
import ast
import hashlib
import json
import os
import re
import site
import shutil
import sys
import time
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.agents.base import BaseAgent
from backend.app.config import settings
from backend.app.database.models import (
    Repository,
    TestCase,
    TestExecution,
    TestPlan,
    TestResult,
)
from backend.app.security.sandbox import SecuritySandbox

DEPENDENCY_SETUP_TIMEOUT_SECONDS = 1800
MAX_REQUIREMENTS_FILE_BYTES = 1024 * 1024
_ENVIRONMENT_LOCKS: Dict[str, asyncio.Lock] = {}


class TestExecutionAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Test Execution Agent",
            description="Executes tests in a workspace-isolated copy with coverage, timeouts, and structured status reporting."
        )

    async def run(
        self,
        session: AsyncSession,
        repository: Repository,
        run_type: str = "initial",
        selected_test_cases: Optional[List[TestCase]] = None,
        custom_workspace_path: Optional[str] = None,
        test_paths: Optional[List[str]] = None,
    ) -> TestExecution:
        workspace_id = f"exec_{uuid.uuid4().hex[:10]}"
        self.dependency_warnings: List[str] = []
        if custom_workspace_path and Path(custom_workspace_path).exists():
            workspace_dir = Path(custom_workspace_path).resolve()
        else:
            workspace_dir = SecuritySandbox.create_isolated_workspace(
                Path(repository.disk_path), workspace_id
            )

        if selected_test_cases is None:
            selected_test_cases = await self._load_approved_test_cases(
                session, repository.id, repository.disk_path
            )
        else:
            selected_test_cases = [
                case for case in selected_test_cases if case.syntax_valid
            ]

        test_dir = workspace_dir / "tests"
        test_dir.mkdir(parents=True, exist_ok=True)
        (test_dir / "__init__.py").touch(exist_ok=True)
        await self._remove_unselected_generated_tests(
            session, repository.id, workspace_dir, selected_test_cases
        )

        for case in selected_test_cases:
            relative_path = (case.file_path or "").replace("\\", "/")
            if not relative_path.startswith("tests/generated/"):
                continue
            target_path = (workspace_dir / case.file_path).resolve()
            if not SecuritySandbox.is_safe_subpath(workspace_dir, target_path):
                raise ValueError(f"Generated test path escapes workspace: {case.file_path}")
            if custom_workspace_path and target_path.exists():
                continue
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_text(case.generated_code, encoding="utf-8")

        report_path = workspace_dir / "report.xml"
        report_path.unlink(missing_ok=True)
        execution = TestExecution(
            id=str(uuid.uuid4()),
            repository_id=repository.id,
            run_type=run_type,
            status="RUNNING",
            workspace_path=str(workspace_dir),
            total_tests=0,
        )
        session.add(execution)
        await session.flush()

        dependency_setup_error = ""
        try:
            python_exe, uses_repository_environment = (
                await self.prepare_repository_environment(
                    workspace_dir, repository.id
                )
            )
        except RuntimeError as exc:
            python_exe = sys.executable
            uses_repository_environment = False
            dependency_setup_error = str(exc)

        pytest_targets = test_paths or ["tests"]
        for test_path in pytest_targets:
            target = (workspace_dir / test_path).resolve()
            if not SecuritySandbox.is_safe_subpath(workspace_dir, target):
                raise ValueError(f"Test path escapes workspace: {test_path}")
        cmd = [
            python_exe,
            "-m", "coverage", "run", "--branch", "--source=.",
            "--omit=tests/*,*/tests/*",
            "-m", "pytest", *pytest_targets, "-v", "--tb=short",
            f"--junitxml={report_path}",
        ]
        env = self._test_environment(
            workspace_dir,
            include_user_site=not uses_repository_environment,
            python_executable=python_exe if uses_repository_environment else None,
        )
        started = time.monotonic()
        stdout_text = ""
        stderr_text = dependency_setup_error
        exit_code = 1
        if not dependency_setup_error:
            try:
                proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    cwd=str(workspace_dir),
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    env=env,
                )
                try:
                    out_bytes, err_bytes = await asyncio.wait_for(
                        proc.communicate(), timeout=float(settings.TEST_TIMEOUT_SECONDS)
                    )
                    stdout_text = out_bytes.decode("utf-8", errors="replace")
                    stderr_text = err_bytes.decode("utf-8", errors="replace")
                    exit_code = proc.returncode if proc.returncode is not None else 1
                except asyncio.TimeoutError:
                    proc.kill()
                    out_bytes, err_bytes = await proc.communicate()
                    stdout_text = out_bytes.decode("utf-8", errors="replace")
                    stderr_text = err_bytes.decode("utf-8", errors="replace")
                    stderr_text += f"\n[Execution timed out after {settings.TEST_TIMEOUT_SECONDS}s]"
                    exit_code = 124
            except OSError as exc:
                stderr_text = f"Subprocess execution failed: {exc}"
                exit_code = 1
        if self.dependency_warnings:
            warning_text = "\n".join(self.dependency_warnings)
            stderr_text = f"{stderr_text}\n{warning_text}".strip()
        duration = time.monotonic() - started

        line_cov = 0.0
        branch_cov = 0.0
        cov_details = {}
        if not dependency_setup_error:
            try:
                cov_proc = await asyncio.create_subprocess_exec(
                    python_exe, "-m", "coverage", "json", "-o", "coverage.json",
                    cwd=str(workspace_dir), env=env,
                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                )
                _, cov_stderr = await cov_proc.communicate()
                if cov_proc.returncode == 0:
                    cov_file = workspace_dir / "coverage.json"
                    cov_data = json.loads(cov_file.read_text(encoding="utf-8"))
                    totals = cov_data.get("totals", {})
                    line_cov = round(float(totals.get("percent_covered", 0.0)), 2)
                    num_branches = int(totals.get("num_branches", 0))
                    covered_branches = int(totals.get("covered_branches", 0))
                    branch_cov = round(
                        covered_branches / num_branches * 100, 2
                    ) if num_branches else 0.0
                    cov_details = totals
                elif cov_stderr:
                    self.logger.warning(
                        "Coverage report failed: %s",
                        cov_stderr.decode("utf-8", errors="replace")[:1000],
                    )
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                self.logger.warning("Unable to read coverage report: %s", exc)

        combined_logs = f"STDOUT:\n{stdout_text}\n\nSTDERR:\n{stderr_text}"
        sanitized_logs = SecuritySandbox.redact_secrets(combined_logs)
        junit_results: Dict[str, Tuple[str, str, float, str]] = {}
        report_error = ""
        if report_path.exists():
            try:
                junit_results = self.parse_junit(report_path)
            except (ET.ParseError, OSError) as exc:
                report_error = f"Invalid JUnit report: {exc}"
        else:
            report_error = dependency_setup_error or (
                "JUnit report was not produced; tests were not collected."
            )

        counts = {"PASSED": 0, "FAILED": 0, "SKIPPED": 0, "ERROR": 0}
        seen_case_ids = set()
        for test_key, (status, detail, test_duration, test_name) in junit_results.items():
            test_classname = test_key.rpartition("::")[0]
            matching_case = None
            for case in selected_test_cases:
                if case.name != test_name:
                    continue
                source_classname = next(
                    (
                        reference.get("test_classname")
                        for reference in case.source_references or []
                        if reference.get("origin") == "repository_test"
                    ),
                    "",
                )
                if not source_classname or source_classname == test_classname:
                    matching_case = case
                    break
            if matching_case:
                seen_case_ids.add(matching_case.id)
            counts[status] += 1
            session.add(TestResult(
                id=str(uuid.uuid4()),
                execution_id=execution.id,
                test_case_id=matching_case.id if matching_case else None,
                test_name=test_key,
                status=status,
                duration_seconds=round(test_duration, 3),
                stack_trace=detail if status in {"FAILED", "ERROR"} else "",
                stdout=stdout_text[:2000],
                stderr=stderr_text[:2000],
                error_message=detail[:1000] if status in {"FAILED", "ERROR"} else "",
            ))

        missing_cases = [
            case for case in selected_test_cases if case.id not in seen_case_ids
        ]
        missing_detail = report_error or "Generated test was not collected by pytest."
        for case in missing_cases:
            counts["ERROR"] += 1
            session.add(TestResult(
                id=str(uuid.uuid4()),
                execution_id=execution.id,
                test_case_id=case.id,
                test_name=case.name,
                status="ERROR",
                duration_seconds=0.0,
                stack_trace=missing_detail,
                stdout=stdout_text[:2000],
                stderr=stderr_text[:2000],
                error_message=missing_detail,
            ))

        if not junit_results and not selected_test_cases:
            counts["ERROR"] += 1
            session.add(TestResult(
                id=str(uuid.uuid4()),
                execution_id=execution.id,
                test_case_id=None,
                test_name="pytest_collection",
                status="ERROR",
                stack_trace=report_error or "No tests were collected.",
                stdout=stdout_text[:2000],
                stderr=stderr_text[:2000],
                error_message=report_error or "No tests were collected.",
            ))
        elif exit_code != 0 and not any(
            counts[key] for key in ("FAILED", "ERROR")
        ):
            detail = f"pytest exited with code {exit_code} without a failing JUnit testcase."
            counts["ERROR"] += 1
            session.add(TestResult(
                id=str(uuid.uuid4()),
                execution_id=execution.id,
                test_case_id=None,
                test_name="pytest_run",
                status="ERROR",
                stack_trace=detail,
                stdout=stdout_text[:2000],
                stderr=stderr_text[:2000],
                error_message=detail,
            ))

        execution.total_tests = sum(counts.values())
        execution.status = (
            "PASSED" if exit_code == 0 and counts["FAILED"] == 0 and counts["ERROR"] == 0
            else "FAILED"
        )
        execution.duration_seconds = round(duration, 3)
        execution.passed_tests = counts["PASSED"]
        execution.failed_tests = counts["FAILED"]
        execution.skipped_tests = counts["SKIPPED"]
        execution.errored_tests = counts["ERROR"]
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
                "passed": counts["PASSED"],
                "failed": counts["FAILED"],
                "errored": counts["ERROR"],
                "duration": execution.duration_seconds,
                "line_coverage": line_cov,
                "branch_coverage": branch_cov,
                "exit_code": exit_code,
            },
        )
        return execution

    @staticmethod
    def _venv_python_path(environment_dir: Path) -> Path:
        if os.name == "nt":
            return environment_dir / "Scripts" / "python.exe"
        return environment_dir / "bin" / "python"

    @staticmethod
    def _repository_environment_root() -> Path:
        workspace_environment_root = (
            settings.WORKSPACES_DIR / "python-environments"
        )
        local_app_data = os.environ.get("LOCALAPPDATA")
        if (
            os.name == "nt"
            and local_app_data
            and len(str(workspace_environment_root)) > 120
        ):
            return (
                Path(local_app_data) / "AUTONOMA" / "python-environments"
            ).resolve()
        return workspace_environment_root.resolve()

    async def prepare_repository_environment(
        self, workspace_dir: Path, repository_id: str
    ) -> Tuple[str, bool]:
        self.dependency_warnings = []
        requirements_path = workspace_dir / "requirements.txt"
        if not requirements_path.exists():
            return sys.executable, False
        if requirements_path.is_symlink() or not SecuritySandbox.is_safe_subpath(
            workspace_dir, requirements_path.resolve()
        ):
            raise RuntimeError("Repository requirements.txt is not a safe file.")
        try:
            if requirements_path.stat().st_size > MAX_REQUIREMENTS_FILE_BYTES:
                raise RuntimeError(
                    "Repository requirements.txt exceeds the 1 MB limit."
                )
            requirements_text = requirements_path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise RuntimeError(
                f"Could not read repository requirements.txt: {exc}"
            ) from exc
        requirement_lines = [
            line.strip()
            for line in requirements_text.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
        if any(
            line.startswith(("-", ".", "/", "\\"))
            or "://" in line
            or " @ " in line
            for line in requirement_lines
        ):
            raise RuntimeError(
                "Repository requirements.txt contains a pip option, URL, or local "
                "path. Only package requirements from the configured package index "
                "are supported."
            )

        used_imports = self._repository_import_roots(workspace_dir)
        selected_requirements = requirement_lines
        skipped_requirements: List[str] = []
        if used_imports:
            selected_requirements = []
            for line in requirement_lines:
                match = re.match(r"([A-Za-z0-9_.-]+)", line)
                if not match:
                    selected_requirements.append(line)
                    continue
                package_name = match.group(1).lower().replace("_", "-")
                import_name = {
                    "beautifulsoup4": "bs4",
                    "openai-whisper": "whisper",
                    "opencv-python": "cv2",
                    "pillow": "PIL",
                    "pyyaml": "yaml",
                    "python-dateutil": "dateutil",
                    "python-dotenv": "dotenv",
                    "scikit-learn": "sklearn",
                }.get(package_name, package_name.replace("-", "_"))
                if import_name in used_imports:
                    selected_requirements.append(line)
                else:
                    skipped_requirements.append(line)
            if skipped_requirements:
                self.dependency_warnings.append(
                    "Repository test environment omitted requirements not imported "
                    "at module load (typically optional/lazy dependencies): "
                    + ", ".join(skipped_requirements)
                )

        install_requirements_path = requirements_path
        if selected_requirements != requirement_lines:
            install_requirements_path = (
                workspace_dir
                / f".autonoma-test-requirements-{uuid.uuid4().hex}.txt"
            )
            if (
                install_requirements_path.exists()
                or install_requirements_path.is_symlink()
                or not SecuritySandbox.is_safe_subpath(
                    workspace_dir, install_requirements_path.resolve()
                )
            ):
                raise RuntimeError(
                    "Temporary test requirements path is not safe to write."
                )
            install_requirements_path.write_text(
                "\n".join(selected_requirements) + "\n", encoding="utf-8"
            )

        requirements_hash = hashlib.sha256(
            (
                requirements_text
                + "\n"
                + "\n".join(selected_requirements)
            ).encode("utf-8")
        ).hexdigest()[:16]
        repository_hash = hashlib.sha256(
            repository_id.encode("utf-8")
        ).hexdigest()[:16]
        environment_root = self._repository_environment_root()
        environment_dir = environment_root / (
            f"{repository_hash}-{requirements_hash}"
        )
        if not SecuritySandbox.is_safe_subpath(environment_root, environment_dir):
            raise RuntimeError("Repository Python environment path is invalid.")

        lock = _ENVIRONMENT_LOCKS.setdefault(
            str(environment_dir), asyncio.Lock()
        )
        async with lock:
            if environment_dir.is_symlink():
                raise RuntimeError("Repository Python environment path is unsafe.")
            python_executable = self._venv_python_path(environment_dir)
            ready_marker = environment_dir / ".autonoma-ready"
            if python_executable.is_file() and ready_marker.is_file():
                return str(python_executable), True

            if environment_dir.exists() and not python_executable.is_file():
                shutil.rmtree(environment_dir)
            environment_root.mkdir(parents=True, exist_ok=True)

            if not python_executable.is_file():
                setup_env = self._test_environment(
                    workspace_dir, include_user_site=False
                )
                await self._run_dependency_command(
                    [sys.executable, "-m", "venv", str(environment_dir)],
                    workspace_dir,
                    setup_env,
                    "Creating repository Python environment",
                )
            install_env = self._test_environment(
                workspace_dir,
                include_user_site=False,
                python_executable=str(python_executable),
            )
            install_command = [
                str(python_executable),
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                "--no-input",
                "--only-binary=:all:",
            ]
            if selected_requirements:
                install_command.extend([
                    "--requirement",
                    str(install_requirements_path),
                ])
            install_command.extend([
                "blinker>=1.9,<2",
                "coverage>=7.4.4",
                "pytest>=8.1.0",
            ])
            await self._run_dependency_command(
                install_command,
                workspace_dir,
                install_env,
                "Installing repository requirements",
            )
            ready_marker.write_text(requirements_hash, encoding="utf-8")
            return str(python_executable), True

    @staticmethod
    def _repository_import_roots(workspace_dir: Path) -> set[str]:
        excluded_directories = {
            ".git", ".venv", "venv", "node_modules", "__pycache__",
            "site-packages",
        }
        imports: set[str] = set()
        found_source = False
        for source_path in workspace_dir.rglob("*.py"):
            if any(part.lower() in excluded_directories for part in source_path.parts):
                continue
            try:
                if (
                    source_path.is_symlink()
                    or not SecuritySandbox.is_safe_subpath(
                        workspace_dir, source_path.resolve()
                    )
                    or source_path.stat().st_size > MAX_REQUIREMENTS_FILE_BYTES
                ):
                    continue
                tree = ast.parse(source_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, SyntaxError):
                continue
            found_source = True
            for node in tree.body:
                if isinstance(node, ast.Import):
                    imports.update(alias.name.split(".", 1)[0] for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    imports.add(node.module.split(".", 1)[0])
        return imports if found_source else set()

    @staticmethod
    async def _run_dependency_command(
        command: List[str],
        workspace_dir: Path,
        env: Dict[str, str],
        description: str,
    ) -> None:
        try:
            process = await asyncio.create_subprocess_exec(
                *command,
                cwd=str(workspace_dir),
                env=env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
        except OSError as exc:
            raise RuntimeError(f"{description} could not start: {exc}") from exc

        try:
            output, _ = await asyncio.wait_for(
                process.communicate(),
                timeout=DEPENDENCY_SETUP_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError as exc:
            process.kill()
            output, _ = await process.communicate()
            detail = SecuritySandbox.redact_secrets(
                output.decode("utf-8", errors="replace")
            )[-2000:]
            raise RuntimeError(
                f"{description} timed out after "
                f"{DEPENDENCY_SETUP_TIMEOUT_SECONDS} seconds. {detail}"
            ) from exc

        if process.returncode != 0:
            detail = SecuritySandbox.redact_secrets(
                output.decode("utf-8", errors="replace")
            )[-4000:]
            raise RuntimeError(
                f"{description} failed with exit code {process.returncode}. {detail}"
            )

    @staticmethod
    def _test_environment(
        workspace_dir: Path,
        include_user_site: bool = True,
        python_executable: Optional[str] = None,
    ) -> Dict[str, str]:
        allowed = (
            "PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "TEMP", "TMP",
            "HOME", "USERPROFILE", "LANG",
        )
        env = {key: os.environ[key] for key in allowed if key in os.environ}
        python_paths = [str(workspace_dir)]
        if include_user_site:
            user_site = site.getusersitepackages()
            if isinstance(user_site, str):
                python_paths.append(user_site)
            else:
                python_paths.extend(user_site)
        else:
            env["PYTHONNOUSERSITE"] = "1"
        env["PYTHONPATH"] = os.pathsep.join(python_paths)
        if python_executable:
            python_directory = str(Path(python_executable).parent)
            env["PATH"] = os.pathsep.join(
                [python_directory, env.get("PATH", "")]
            )
        return env

    @staticmethod
    def parse_junit(path: Path) -> Dict[str, Tuple[str, str, float, str]]:
        results = {}
        root = ET.parse(path).getroot()
        for testcase in root.iter("testcase"):
            status, detail = "PASSED", ""
            for child in testcase:
                if child.tag == "failure":
                    status, detail = "FAILED", child.text or child.get("message", "")
                elif child.tag == "error":
                    status, detail = "ERROR", child.text or child.get("message", "")
                elif child.tag == "skipped":
                    status, detail = "SKIPPED", child.text or child.get("message", "")
            name = testcase.get("name", "unknown")
            classname = testcase.get("classname", "")
            key = f"{classname}::{name}" if classname else name
            results[key] = (status, detail, float(testcase.get("time", "0")), name)
        return results

    @staticmethod
    async def _load_approved_test_cases(
        session: AsyncSession,
        repository_id: str,
        repository_path: Optional[str] = None,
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
            TestCase.syntax_valid.is_(True),
        )
        if latest_plan_id is None:
            statement = statement.where(TestCase.test_plan_id.is_(None))
        else:
            statement = statement.where(TestCase.test_plan_id == latest_plan_id)

        statement = statement.order_by(TestCase.created_at.desc(), TestCase.id.desc())
        result = await session.execute(statement)
        unique_cases: List[TestCase] = []
        seen_paths = set()
        seen_source_tests = set()
        repository_root = Path(repository_path).resolve() if repository_path else None
        from backend.app.agents.generation import TestGenerationAgent

        for case in result.scalars().all():
            path = case.file_path or case.id
            is_generated_case = path.replace("\\", "/").startswith(
                "tests/generated/"
            )
            if is_generated_case and path in seen_paths:
                continue
            if is_generated_case:
                seen_paths.add(path)
            else:
                classname = next(
                    (
                        reference.get("test_classname")
                        for reference in case.source_references or []
                        if reference.get("origin") == "repository_test"
                    ),
                    "",
                )
                source_key = (path, classname, case.name)
                if source_key in seen_source_tests:
                    continue
                seen_source_tests.add(source_key)

            if (
                repository_root
                and path.replace("\\", "/").startswith("tests/generated/")
            ):
                source_path = (
                    repository_root / (case.target_file or "")
                ).resolve()
                source = ""
                if (
                    SecuritySandbox.is_safe_subpath(repository_root, source_path)
                    and source_path.is_file()
                    and source_path.suffix == ".py"
                ):
                    source = source_path.read_text(
                        encoding="utf-8", errors="replace"
                    )
                source_functions = TestGenerationAgent._source_functions(source)
                if not TestGenerationAgent._is_behavioral_test(
                    case.generated_code,
                    {
                        "category": case.category,
                        "target_functionality": case.target_functionality,
                    },
                    source_functions,
                ):
                    case.is_approved = False
                    case.syntax_valid = False
                    case.syntax_error = (
                        "Generated test does not call a function from its target "
                        "source; it is excluded from execution."
                    )
                    continue

            unique_cases.append(case)
        return unique_cases

    @staticmethod
    async def _remove_unselected_generated_tests(
        session: AsyncSession,
        repository_id: str,
        workspace_dir: Path,
        selected_test_cases: List[TestCase],
    ) -> None:
        statement = select(TestCase).where(
            TestCase.repository_id == repository_id
        )
        result = await session.execute(statement)
        selected_paths = {
            case.file_path.replace("\\", "/")
            for case in selected_test_cases
            if case.file_path
        }
        workspace_root = workspace_dir.resolve()
        for case in result.scalars().all():
            relative_path = (case.file_path or "").replace("\\", "/")
            if (
                not relative_path.startswith("tests/generated/")
                or relative_path in selected_paths
            ):
                continue
            target_path = (workspace_root / relative_path).resolve()
            if (
                SecuritySandbox.is_safe_subpath(workspace_root, target_path)
                and target_path.is_file()
            ):
                target_path.unlink()
