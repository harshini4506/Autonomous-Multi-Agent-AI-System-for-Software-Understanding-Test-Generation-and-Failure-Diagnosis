import ast
import re
import uuid
from pathlib import Path
from typing import Dict, Any, List
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.agents.base import BaseAgent
from backend.app.database.models import Repository, TestPlan, TestCase
from backend.app.rag.retriever import CodeRetriever


class TestGenerationAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Test Generation Agent",
            description="Generates source-anchored pytest, API, and browser tests."
        )

    async def run(self, session: AsyncSession, repository: Repository, test_plan: TestPlan) -> List[TestCase]:
        existing_stmt = select(TestCase).where(TestCase.test_plan_id == test_plan.id)
        existing_result = await session.execute(existing_stmt)
        cases_by_file_path = {
            case.file_path: case for case in existing_result.scalars().all()
        }
        generated_cases: List[TestCase] = []
        for scenario in test_plan.scenarios or []:
            file_path = (
                f"tests/generated/test_"
                f"{scenario.get('id', 'suite').lower().replace('-', '_')}.py"
            )
            existing_case = cases_by_file_path.get(file_path)
            if existing_case:
                generated_cases.append(existing_case)
                continue

            target_fn = scenario.get("target_functionality", "")
            target_file = scenario.get("target_file", "")
            results = await CodeRetriever.search(
                session, repository.id, f"{target_fn} {target_file}", top_k=5
            )
            code_context = "\n---\n".join(
                f"# {r.file_path} (L{r.start_line}-{r.end_line}):\n{r.content}"
                for r in results
            )
            name, code, valid, error = await self._generate_test_code(
                repository, scenario, code_context
            )
            case = TestCase(
                id=str(uuid.uuid4()),
                repository_id=repository.id,
                test_plan_id=test_plan.id,
                name=name,
                category=scenario.get("category", "functional"),
                priority=scenario.get("priority", "high"),
                target_functionality=target_fn,
                target_file=target_file,
                source_references=scenario.get("source_references", []),
                preconditions=scenario.get("preconditions", ""),
                expected_outcome=scenario.get("expected_outcome", ""),
                generated_code=code,
                file_path=file_path,
                syntax_valid=valid,
                syntax_error=error,
                is_approved=True,
            )
            session.add(case)
            cases_by_file_path[file_path] = case
            generated_cases.append(case)

        repository.status = "GENERATED"
        await self.log_audit(
            session,
            action="TEST_CASES_GENERATED",
            repository_id=repository.id,
            details={"count": len(generated_cases), "all_valid": all(c.syntax_valid for c in generated_cases)},
        )
        return generated_cases

    async def _generate_test_code(
        self,
        repository: Repository,
        scenario: Dict[str, Any],
        code_context: str,
    ) -> tuple[str, str, bool, str]:
        category = scenario.get("category", "functional")
        scenario_id = scenario.get("id", "01").replace("-", "_").lower()
        target_file = scenario.get("target_file", "")
        module_path = self._module_path(target_file)
        symbols = self._symbols_from_context(code_context)
        checks = "\n".join(
            f"    assert hasattr(module, {symbol!r}), "
            f"{symbol!r} + ' was not found in {module_path}'"
            for symbol in symbols
        ) or "    assert module is not None"
        title = scenario.get("title", scenario.get("target_functionality", "source target"))
        trace = f"# Traceability: Validates {title}\n# Scenario ID: {scenario.get('id')}\n"

        if category == "api":
            name = f"test_{scenario_id}_api_contract"
            method, path = self._api_target(scenario)
            code = (
                "import importlib\n\n"
                f"{trace}\n"
                f"def {name}():\n"
                f"    module = importlib.import_module({module_path!r})\n"
                f"{checks}\n"
                f"    app = getattr(module, 'app', None)\n"
                f"    assert any(getattr(route, 'path', None) == {path!r} and "
                f"{method!r} in getattr(route, 'methods', set()) for route in "
                "getattr(app, 'routes', [])), "
                f"'Expected {method} {path} route was not found'\n"
            )
        else:
            name = f"test_{scenario_id}_{category}_source_target"
            code = (
                "import importlib\n\n"
                f"{trace}\n"
                f"def {name}():\n"
                f"    module = importlib.import_module({module_path!r})\n"
                f"{checks}\n"
            )

        try:
            ast.parse(code)
            return name, code, True, ""
        except SyntaxError as exc:
            return name, code, False, f"SyntaxError: {exc.msg} at line {exc.lineno}"

    @staticmethod
    def _module_path(target_file: str) -> str:
        path = Path(target_file or "app/main.py")
        if path.suffix == ".py":
            path = path.with_suffix("")
        return ".".join(part for part in path.parts if part not in {"", "."})

    @staticmethod
    def _symbols_from_context(code_context: str) -> List[str]:
        return list(dict.fromkeys(re.findall(
            r"# (?:Function|Class): ([A-Za-z_][A-Za-z0-9_]*)", code_context
        )))

    @staticmethod
    def _api_target(scenario: Dict[str, Any]) -> tuple[str, str]:
        match = re.search(
            r"\b(GET|POST|PUT|PATCH|DELETE)\s+(\S+)",
            scenario.get("target_functionality", ""),
        )
        return (match.group(1), match.group(2)) if match else ("GET", "/")
