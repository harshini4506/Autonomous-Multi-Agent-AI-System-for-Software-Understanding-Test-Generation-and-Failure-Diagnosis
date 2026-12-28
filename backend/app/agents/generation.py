import asyncio
import ast
import json
import os
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.agents.base import BaseAgent
from backend.app.config import settings
from backend.app.database.models import Repository, TestCase, TestPlan
from backend.app.security.sandbox import SecuritySandbox


class TestGenerationAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Test Generation Agent",
            description="Generates behavior-focused pytest tests from source-anchored contracts."
        )

    async def run(
        self, session: AsyncSession, repository: Repository, test_plan: TestPlan
    ) -> List[TestCase]:
        existing_stmt = select(TestCase).where(TestCase.test_plan_id == test_plan.id)
        existing_result = await session.execute(existing_stmt)
        existing_cases = existing_result.scalars().all()
        cases_by_file_path = {
            case.file_path: case for case in existing_cases
            if case.file_path.replace("\\", "/").startswith("tests/generated/")
        }
        generated_cases: List[TestCase] = []
        new_cases: List[TestCase] = []
        for scenario in test_plan.scenarios or []:
            file_path = (
                f"tests/generated/test_"
                f"{scenario.get('id', 'suite').lower().replace('-', '_')}.py"
            )
            existing_case = cases_by_file_path.get(file_path)
            source_path = (Path(repository.disk_path) / scenario.get(
                "target_file", ""
            )).resolve()
            source = ""
            if SecuritySandbox.is_safe_subpath(Path(repository.disk_path), source_path):
                if source_path.is_file() and source_path.suffix == ".py":
                    source = source_path.read_text(encoding="utf-8", errors="replace")
            source_functions = self._source_functions(source)
            if existing_case and self._is_behavioral_test(
                existing_case.generated_code, scenario, source_functions
            ):
                generated_cases.append(existing_case)
                continue

            name, code, valid, error = await self._generate_test_code(
                scenario, source
            )
            if not valid or not code:
                if existing_case:
                    await session.delete(existing_case)
                    cases_by_file_path.pop(file_path, None)
                continue

            case = existing_case or TestCase(
                id=str(uuid.uuid4()),
                repository_id=repository.id,
                test_plan_id=test_plan.id,
                file_path=file_path,
            )
            case.name = name
            case.category = scenario.get("category", "functional")
            case.priority = scenario.get("priority", "high")
            case.target_functionality = scenario.get("target_functionality", "")
            case.target_file = scenario.get("target_file", "")
            case.source_references = scenario.get("source_references", [])
            case.preconditions = scenario.get("preconditions", "")
            case.expected_outcome = scenario.get("expected_outcome", "")
            case.generated_code = code
            case.syntax_valid = valid
            case.syntax_error = error
            case.is_approved = False
            if existing_case is None:
                session.add(case)
            cases_by_file_path[file_path] = case
            generated_cases.append(case)
            new_cases.append(case)

        executable_cases = [case for case in new_cases if case.syntax_valid]
        if executable_cases:
            await session.flush()
            await self._gate_generated_tests(session, repository, executable_cases)

        generated_cases.extend(
            await self._discover_repository_tests(
                session, repository, test_plan, existing_cases
            )
        )
        repository.status = "GENERATED"
        await self.log_audit(
            session,
            action="TEST_CASES_GENERATED",
            repository_id=repository.id,
            details={
                "count": len(generated_cases),
                "all_valid": all(case.syntax_valid for case in generated_cases),
                "awaiting_approval": sum(
                    not case.is_approved for case in generated_cases
                ),
            },
        )
        return generated_cases

    @staticmethod
    def _test_functions(
        nodes: List[ast.stmt], class_name: str = ""
    ) -> List[Tuple[ast.FunctionDef | ast.AsyncFunctionDef, str]]:
        found = []
        for node in nodes:
            if isinstance(node, ast.ClassDef):
                found.extend(
                    TestGenerationAgent._test_functions(node.body, node.name)
                )
            elif (
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name.startswith("test_")
            ):
                found.append((node, class_name))
        return found

    async def _discover_repository_tests(
        self,
        session: AsyncSession,
        repository: Repository,
        test_plan: TestPlan,
        existing_cases: List[TestCase],
    ) -> List[TestCase]:
        repository_root = Path(repository.disk_path).resolve()
        existing_source_cases = {}
        for case in existing_cases:
            if case.file_path.replace("\\", "/").startswith("tests/generated/"):
                continue
            test_classname = next(
                (
                    reference.get("test_classname")
                    for reference in case.source_references or []
                    if reference.get("origin") == "repository_test"
                ),
                "",
            )
            existing_source_cases[
                (case.file_path, test_classname, case.name)
            ] = case

        discovered = []
        excluded_directories = {
            ".git", ".venv", "venv", "node_modules", "__pycache__",
        }
        for test_path in sorted(repository_root.rglob("*.py")):
            if (
                test_path.is_symlink()
                or any(part.lower() in excluded_directories for part in test_path.parts)
                or not SecuritySandbox.is_safe_subpath(
                    repository_root, test_path.resolve()
                )
            ):
                continue
            relative_path = test_path.relative_to(repository_root).as_posix()
            normalized_path = relative_path.lower()
            if (
                normalized_path.startswith("tests/generated/")
                or not (
                    "tests" in {part.lower() for part in Path(relative_path).parts}
                    or Path(relative_path).name.lower().startswith("test_")
                    or Path(relative_path).name.lower().endswith("_test.py")
                )
            ):
                continue
            try:
                if test_path.stat().st_size > 1024 * 1024:
                    continue
                source = test_path.read_text(encoding="utf-8")
                tree = ast.parse(source)
            except (OSError, UnicodeError, SyntaxError):
                continue

            imported_functions = {}
            for node in tree.body:
                if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    for alias in node.names:
                        imported_functions[alias.asname or alias.name] = node.module
            module_name = relative_path[:-3].replace("/", ".").replace("\\", ".")

            for function, class_name in self._test_functions(tree.body):
                test_classname = (
                    f"{module_name}.{class_name}" if class_name else module_name
                )
                calls = set()
                assertions = []
                for node in ast.walk(function):
                    if isinstance(node, ast.Call):
                        if isinstance(node.func, ast.Name):
                            calls.add(node.func.id)
                        elif isinstance(node.func, ast.Attribute):
                            calls.add(node.func.attr)
                            if node.func.attr.startswith("assert"):
                                assertion = ast.get_source_segment(source, node)
                                if assertion:
                                    assertions.append(" ".join(assertion.split()))
                    elif isinstance(node, ast.Assert):
                        assertion = ast.get_source_segment(source, node)
                        if assertion:
                            assertions.append(" ".join(assertion.split()))

                target_symbol = ""
                target_file = relative_path
                for name, module in imported_functions.items():
                    if name not in calls:
                        continue
                    module_path = (
                        repository_root
                        / (module.replace(".", os.sep) + ".py")
                    ).resolve()
                    if not module_path.is_file():
                        module_path = (
                            repository_root
                            / module.replace(".", os.sep)
                            / "__init__.py"
                        ).resolve()
                    if (
                        SecuritySandbox.is_safe_subpath(repository_root, module_path)
                        and module_path.is_file()
                    ):
                        target_symbol = name
                        target_file = module_path.relative_to(repository_root).as_posix()
                        break

                readable_name = re.sub(
                    r"^test_", "", function.name
                ).replace("_", " ")
                description = ast.get_docstring(function) or (
                    f"Exercises {readable_name}."
                )
                lowered_name = function.name.lower()
                category = (
                    "negative"
                    if any(term in lowered_name for term in (
                        "reject", "invalid", "empty", "unsupported", "error",
                    ))
                    else "boundary"
                    if any(term in lowered_name for term in (
                        "boundary", "long", "limit", "maximum", "minimum", "chunk",
                    ))
                    else "functional"
                )
                expected_outcome = (
                    "Assertions: " + "; ".join(dict.fromkeys(assertions[:3]))
                    if assertions
                    else "The existing repository test completes without an error."
                )
                case = existing_source_cases.get(
                    (relative_path, test_classname, function.name)
                )
                if case is None:
                    case = TestCase(
                        id=str(uuid.uuid4()),
                        repository_id=repository.id,
                        test_plan_id=test_plan.id,
                        file_path=relative_path,
                    )
                    session.add(case)

                function_source = ast.get_source_segment(source, function) or ""
                case.name = function.name
                case.category = category
                case.priority = "high"
                case.target_functionality = (
                    f"{target_symbol}: {description}" if target_symbol else description
                )
                case.target_file = target_file
                case.source_references = [{
                    "file": relative_path,
                    "line": function.lineno,
                    "origin": "repository_test",
                    "test_classname": test_classname,
                }]
                case.preconditions = "Run the repository's existing test suite."
                case.expected_outcome = expected_outcome
                case.generated_code = function_source
                case.syntax_valid = bool(function_source)
                case.syntax_error = ""
                case.is_approved = True
                discovered.append(case)

        return discovered

    async def _gate_generated_tests(
        self,
        session: AsyncSession,
        repository: Repository,
        cases: List[TestCase],
    ) -> None:
        workspace = SecuritySandbox.create_isolated_workspace(
            Path(repository.disk_path), f"gen_{uuid.uuid4().hex[:10]}"
        )
        test_paths = []
        for case in cases:
            target = (workspace / case.file_path).resolve()
            if not SecuritySandbox.is_safe_subpath(workspace, target):
                raise ValueError(f"Generated test path escapes workspace: {case.file_path}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(case.generated_code, encoding="utf-8")
            test_paths.append(case.file_path)

        from backend.app.agents.execution import TestExecutionAgent

        execution_agent = TestExecutionAgent()
        try:
            python_executable, uses_repository_environment = (
                await execution_agent.prepare_repository_environment(
                    workspace, repository.id
                )
            )
        except RuntimeError as exc:
            for case in cases:
                case.syntax_valid = False
                case.syntax_error = f"Repository dependency setup failed: {exc}"
            return

        command = [
            python_executable, "-m", "pytest", "--collect-only", "-q", *test_paths
        ]
        env = execution_agent._test_environment(
            workspace,
            include_user_site=not uses_repository_environment,
            python_executable=(
                python_executable if uses_repository_environment else None
            ),
        )
        try:
            process = await asyncio.create_subprocess_exec(
                *command,
                cwd=str(workspace),
                env=env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(), timeout=float(settings.TEST_TIMEOUT_SECONDS)
                )
            except asyncio.TimeoutError:
                process.kill()
                stdout, stderr = await process.communicate()
                stderr += b"\nCollection timed out."
                process.returncode = 124
        except OSError as exc:
            for case in cases:
                case.syntax_valid = False
                case.syntax_error = f"pytest collection could not start: {exc}"
            return

        if process.returncode != 0:
            detail = SecuritySandbox.redact_secrets(
                (stdout + b"\n" + stderr).decode("utf-8", errors="replace")
            )[:4000]
            for case in cases:
                case.syntax_valid = False
                case.syntax_error = f"pytest --collect-only failed:\n{detail}"
            return

        execution = await execution_agent.run(
            session=session,
            repository=repository,
            run_type="generation_gate",
            selected_test_cases=cases,
            custom_workspace_path=str(workspace),
            test_paths=test_paths,
        )
        if execution.failed_tests or execution.errored_tests:
            from backend.app.agents.diagnosis import FailureDiagnosisAgent

            await FailureDiagnosisAgent().run(session, execution)

    async def _generate_test_code(
        self,
        scenario: Dict[str, Any],
        source: str,
    ) -> Tuple[str, str, bool, str]:
        scenario_id = re.sub(
            r"[^a-zA-Z0-9_]", "_", str(scenario.get("id", "01")).lower()
        )
        function_name = f"test_{scenario_id}_behavior"
        checks = scenario.get("checks", [])
        source_functions = self._source_functions(source)
        fallback = self._docstring_contract_test(
            scenario, source_functions, function_name
        )
        if fallback:
            return function_name, fallback, True, ""
        if not checks:
            return (
                function_name,
                "",
                False,
                "No contract-grounded behavioral test could be generated because the "
                "repository evidence does not define a verifiable expected result. "
                "Existing repository tests remain eligible for automatic execution.",
            )

        prompt = (
            "Write exactly one executable pytest function as Python source. "
            "Use only the supplied checks as assertions; do not invent expected values. "
            "Import the exact target module and call its target function. "
            "Return code only, with no markdown fences.\n"
            f"Test function name: {function_name}\n"
            f"Scenario: {json.dumps(scenario, ensure_ascii=False)}\n"
            f"Concrete checks: {json.dumps(checks, ensure_ascii=False)}\n"
            f"Target source:\n```python\n{source[:12000]}\n```\n"
            f"Source functions: {json.dumps(source_functions, ensure_ascii=False)}"
        )
        system_prompt = (
            "You generate behavior tests. A test must invoke application behavior and "
            "assert a concrete result from a supplied contract. Do not write import-only, "
            "hasattr-only, route-existence-only, or tautological tests."
        )
        try:
            generated = await self.generate_completion(
                prompt, system_prompt, temperature=0.1
            )
            generated = self._strip_code_fence(generated)
            if checks and self._is_behavioral_test(
                generated, scenario, source_functions
            ):
                ast.parse(generated)
                return function_name, generated, True, ""
        except (SyntaxError, ValueError, TypeError):
            pass

        return (
            function_name,
            "",
            False,
            "No contract-grounded behavioral test could be generated because the "
            "repository evidence does not define a verifiable expected result. "
            "Existing repository tests remain eligible for automatic execution.",
        )

    @staticmethod
    def _source_functions(source: str) -> List[Dict[str, Any]]:
        if not source:
            return []
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return []
        return [
            {
                "name": node.name,
                "args": [arg.arg for arg in node.args.args],
                "docstring": ast.get_docstring(node) or "",
                "line": node.lineno,
            }
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]

    @classmethod
    def _docstring_contract_test(
        cls,
        scenario: Dict[str, Any],
        functions: List[Dict[str, Any]],
        test_name: str,
    ) -> Optional[str]:
        target = scenario.get("target_symbol")
        selected = next((fn for fn in functions if fn["name"] == target), None)
        if selected is None and len(functions) == 1:
            selected = functions[0]
        if selected is None:
            expected_target = str(scenario.get("target_functionality", "")).lower()
            selected = next(
                (fn for fn in functions if fn["name"].lower() in expected_target),
                None,
            )
        if selected is None:
            return None

        docstring = selected["docstring"]
        match = re.search(
            r"(?:maximum|max(?:imum)?|ceiling|cap)[\s\S]{0,120}?"
            r"(?:is|of|=)\s*\$?(\d+(?:\.\d+)?)",
            docstring,
            re.IGNORECASE,
        )
        if not match:
            return None
        limit = float(match.group(1))
        if not selected["args"]:
            return None

        module_path = cls._module_path(str(scenario.get("target_file", "")))
        arguments = []
        for arg in selected["args"]:
            normalized = arg.lower()
            if any(token in normalized for token in ("tier", "level", "plan")):
                value = "VIP"
            elif any(token in normalized for token in ("amount", "total", "price", "subtotal", "value")):
                value = max(1000, int(limit * 10 + 1))
            else:
                return None
            arguments.append(f"{arg}={value!r}")
        call = f"module.{selected['name']}({', '.join(arguments)})"
        return (
            "import importlib\n\n"
            f"module = importlib.import_module({module_path!r})\n\n"
            f"def {test_name}():\n"
            f"    result = {call}\n"
            f"    assert result <= {limit!r}\n"
        )

    @staticmethod
    def _is_behavioral_test(
        code: str,
        scenario: Optional[Dict[str, Any]] = None,
        source_functions: Optional[List[Dict[str, Any]]] = None,
    ) -> bool:
        try:
            tree = ast.parse(code)
        except SyntaxError:
            return False
        tests = [
            node for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name.startswith("test_")
        ]
        if not tests:
            return False
        test = tests[0]
        if (scenario or {}).get("category") == "api":
            http_methods = {"get", "post", "put", "patch", "delete"}
            response_names = set()
            payload_names = set()
            for node in ast.walk(test):
                if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                    call = node.value
                    if (
                        isinstance(call.func, ast.Attribute)
                        and call.func.attr.lower() in http_methods
                    ):
                        response_names.update(
                            target.id for target in node.targets
                            if isinstance(target, ast.Name)
                        )
                    elif (
                        isinstance(call.func, ast.Attribute)
                        and call.func.attr == "json"
                        and any(
                            isinstance(child, ast.Name)
                            and child.id in response_names
                            for child in ast.walk(call.func.value)
                        )
                    ):
                        payload_names.update(
                            target.id for target in node.targets
                            if isinstance(target, ast.Name)
                        )
            for assertion in (
                node for node in ast.walk(test) if isinstance(node, ast.Assert)
            ):
                if any(
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "json"
                    and any(
                        isinstance(child, ast.Name)
                        and child.id in response_names
                        for child in ast.walk(node.func.value)
                    )
                    for node in ast.walk(assertion.test)
                ) or any(
                    isinstance(node, ast.Name) and node.id in payload_names
                    for node in ast.walk(assertion.test)
                ):
                    return bool(response_names)
            return False

        known_functions = {
            str(function.get("name"))
            for function in (source_functions or [])
            if function.get("name")
        }
        if not known_functions:
            return False
        target_symbol = (scenario or {}).get("target_symbol")
        if target_symbol in known_functions:
            known_functions = {target_symbol}

        def is_target_call(node: ast.AST) -> bool:
            if not isinstance(node, ast.Call):
                return False
            function = node.func
            name = (
                function.id if isinstance(function, ast.Name)
                else function.attr if isinstance(function, ast.Attribute)
                else ""
            )
            return name in known_functions

        target_calls = [
            node for node in ast.walk(test)
            if is_target_call(node)
        ]
        if not target_calls:
            return False

        result_names = set()
        for node in ast.walk(test):
            if isinstance(node, ast.Assign) and any(
                is_target_call(child) for child in ast.walk(node.value)
            ):
                result_names.update(
                    target.id for target in node.targets
                    if isinstance(target, ast.Name)
                )
            elif isinstance(node, ast.AnnAssign) and node.value is not None and any(
                is_target_call(child) for child in ast.walk(node.value)
            ) and isinstance(node.target, ast.Name):
                result_names.add(node.target.id)

        for assertion in (
            node for node in ast.walk(test) if isinstance(node, ast.Assert)
        ):
            if any(is_target_call(node) for node in ast.walk(assertion.test)):
                return True
            if result_names and any(
                isinstance(node, ast.Name) and node.id in result_names
                for node in ast.walk(assertion.test)
            ):
                return True

        return any(
            isinstance(node, (ast.With, ast.AsyncWith))
            and any(
                isinstance(context, ast.Call)
                and isinstance(context.func, ast.Attribute)
                and context.func.attr == "raises"
                for item in node.items
                for context in ast.walk(item.context_expr)
            )
            and any(
                is_target_call(child)
                for statement in node.body
                for child in ast.walk(statement)
            )
            for node in ast.walk(test)
        )

    @staticmethod
    def _strip_code_fence(code: str) -> str:
        stripped = code.strip()
        if stripped.startswith("```"):
            stripped = re.sub(r"^```(?:python)?\s*", "", stripped)
            stripped = re.sub(r"\s*```$", "", stripped)
        return stripped.strip()

    @staticmethod
    def _module_path(target_file: str) -> str:
        path = Path(target_file or "app/main.py")
        if path.suffix == ".py":
            path = path.with_suffix("")
        return ".".join(part for part in path.parts if part not in {"", "."})
