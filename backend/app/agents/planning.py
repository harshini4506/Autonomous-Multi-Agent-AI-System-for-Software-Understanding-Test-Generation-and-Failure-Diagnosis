import json
import re
import uuid
from typing import Dict, Any, List
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.agents.base import BaseAgent
from backend.app.database.models import Repository, RepositoryAnalysis, TestPlan

class AIPlanningAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="AI Planning Agent",
            description="Derives comprehensive test strategies, requirements, edge-case matrices, and scenario prioritizations from repository evidence."
        )

    async def run(self, session: AsyncSession, repository: Repository) -> TestPlan:
        # Fetch analysis
        stmt = select(RepositoryAnalysis).where(RepositoryAnalysis.repository_id == repository.id)
        res = await session.execute(stmt)
        analysis = res.scalars().first()

        detected_functionalities = (
            analysis.detected_functionalities if analysis else []
        )
        funcs = [
            functionality
            for functionality in detected_functionalities
            if functionality.get("category") != "api"
            and not str(functionality.get("name", "")).lower().startswith("test_")
            and not any(
                part.lower() in {"test", "tests"}
                for part in str(functionality.get("target_file", ""))
                .replace("\\", "/")
                .split("/")
            )
        ]
        apis = analysis.detected_apis if analysis else []

        evidence_snippets = [
            (
                f"Function: {fn.get('target_symbol', fn.get('name', ''))} "
                f"({fn.get('target_file', 'unknown')}):\n"
                f"Signature parameters: {json.dumps(fn.get('args', []))}\n"
                f"Docstring contract: {fn.get('docstring', '')}"
            )
            for fn in funcs[:12]
            if fn.get("category") != "api"
        ]

        context_prompt = (
            f"Repository: {repository.name}\n"
            f"Primary Language: {repository.primary_language}\n"
            f"Detected Functionalities: {json.dumps(funcs, indent=2)}\n"
            f"API Endpoints: {json.dumps(apis, indent=2)}\n\n"
            f"Source Evidence Snippets:\n" + "\n---\n".join(evidence_snippets[:5]) + "\n\n"
            "Task: Generate a structured test plan with executable, concrete checks. "
            "Derive expected values only from explicit docstrings, type constraints, or API schemas. "
            "For every check include a call expression, an assertion expression, and a source citation. "
            "If no documented oracle exists, set checks to [] and explain that the scenario "
            "cannot safely become an executable test from current repository evidence."
        )

        sys_prompt = (
            "You are an expert QA Software Architect. Output a JSON object with keys 'title', 'strategy_summary', and 'scenarios'. "
            "Each scenario must have 'id', 'title', 'category' (functional, negative, boundary, api, regression), 'priority' (critical, high, medium, low), "
            "'target_functionality', 'target_file', 'description', 'preconditions', 'expected_outcome', and 'source_references'."
            " Add 'checks' as a list of {call, expect, source} objects."
        )

        response_text = await self.generate_completion(context_prompt, sys_prompt, temperature=0.2, response_format_json=True)

        try:
            plan_data = json.loads(response_text)
        except Exception:
            plan_data = self._generate_fallback_plan(funcs, apis)

        scenarios = plan_data.get("scenarios", [])
        if not isinstance(scenarios, list):
            scenarios = []
        scenarios = [
            scenario for scenario in scenarios
            if isinstance(scenario, dict) and scenario.get("id")
        ]
        if scenarios:
            scenarios = self._attach_documented_checks(scenarios, funcs)
        else:
            scenarios = self._expand_inventory_plan(funcs, apis)
        if not scenarios:
            scenarios = self._generate_fallback_plan(funcs, apis)["scenarios"]

        test_plan = TestPlan(
            id=str(uuid.uuid4()),
            repository_id=repository.id,
            title=plan_data.get("title", f"AI Test Plan for {repository.name}"),
            strategy_summary=plan_data.get("strategy_summary", "Systematic test plan incorporating domain rules, input boundary checks, and API contract validation."),
            scenarios=scenarios,
            approved=False  # Requires human or automatic approval before execution
        )

        session.add(test_plan)
        repository.status = "PLANNED"

        await self.log_audit(
            session,
            action="TEST_PLAN_CREATED",
            repository_id=repository.id,
            details={"plan_id": test_plan.id, "scenario_count": len(scenarios)}
        )

        return test_plan

    @staticmethod
    def _attach_documented_checks(
        scenarios: List[Dict[str, Any]],
        functionalities: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        by_file_and_symbol = {
            (
                item.get("target_file", ""),
                item.get("target_symbol", item.get("name", "")),
            ): item
            for item in functionalities
            if item.get("category") != "api"
        }
        for scenario in scenarios:
            if scenario.get("checks"):
                continue
            target_file = scenario.get("target_file", "")
            target_text = str(scenario.get("target_functionality", "")).lower()
            candidate = next(
                (
                    item for (path, symbol), item in by_file_and_symbol.items()
                    if path == target_file and symbol.lower() in target_text
                ),
                None,
            )
            if candidate is None:
                matching = [
                    item for (path, _), item in by_file_and_symbol.items()
                    if path == target_file
                ]
                candidate = matching[0] if len(matching) == 1 else None
            if candidate is None:
                continue
            docstring = candidate.get("docstring", "")
            limit_match = re.search(
                r"(?:maximum|max(?:imum)?|ceiling|cap)[\s\S]{0,120}?"
                r"(?:is|of|=)\s*\$?(\d+(?:\.\d+)?)",
                docstring,
                re.IGNORECASE,
            )
            if not limit_match:
                continue
            args = candidate.get("args", [])
            call_args = {}
            for arg in args:
                name = str(arg).lower()
                if any(term in name for term in ("tier", "level", "plan")):
                    call_args[arg] = "VIP"
                elif any(term in name for term in ("amount", "total", "price", "subtotal", "value")):
                    call_args[arg] = max(1000, int(float(limit_match.group(1)) * 10 + 1))
                else:
                    call_args = {}
                    break
            if call_args:
                call = (
                    f"{candidate.get('target_symbol', candidate.get('name'))}"
                    f"({', '.join(f'{key}={value!r}' for key, value in call_args.items())})"
                )
                scenario["checks"] = [{
                    "call": call,
                    "expect": f"result <= {float(limit_match.group(1))!r}",
                    "source": f"{target_file}:docstring",
                }]
        return scenarios

    def _generate_fallback_plan(self, funcs: List[Dict[str, Any]], apis: List[Dict[str, Any]]) -> Dict[str, Any]:
        scenarios = []
        counter = 1

        for f in funcs:
            # Positive functional
            scenarios.append({
                "id": f"SCEN-{counter:02d}",
                "title": f"Verify {f['name']} Standard Flow",
                "category": "functional",
                "priority": "critical" if counter == 1 else "high",
                "target_functionality": f["name"],
                "target_file": f.get("target_file", "main.py"),
                "description": f"Validates expected happy-path behavior for {f['name']}.",
                "preconditions": "Valid inputs supplied conforming to type specifications.",
                "expected_outcome": "Returns expected result without exceptions.",
                "source_references": [{"file": f.get("target_file", "main.py")}]
            })
            counter += 1

            # Boundary scenario
            scenarios.append({
                "id": f"SCEN-{counter:02d}",
                "title": f"Verify {f['name']} Boundary & Thresholds",
                "category": "boundary",
                "priority": "high",
                "target_functionality": f["name"],
                "target_file": f.get("target_file", "main.py"),
                "description": f"Evaluates edge conditions, maximum thresholds, and zero values for {f['name']}.",
                "preconditions": "Inputs at boundary extremities (0, maximum allowed value, ceiling).",
                "expected_outcome": "Enforces bounds strictly and maintains invariant integrity.",
                "source_references": [{"file": f.get("target_file", "main.py")}]
            })
            counter += 1

            # Negative validation
            scenarios.append({
                "id": f"SCEN-{counter:02d}",
                "title": f"Verify {f['name']} Error Handling on Invalid Data",
                "category": "negative",
                "priority": "medium",
                "target_functionality": f["name"],
                "target_file": f.get("target_file", "main.py"),
                "description": f"Ensures invalid or malformed data triggers controlled exceptions rather than unhandled crashes.",
                "preconditions": "Negative or malformed inputs.",
                "expected_outcome": "Raises appropriate validation exception.",
                "source_references": [{"file": f.get("target_file", "main.py")}]
            })
            counter += 1

        for a in apis:
            scenarios.append({
                "id": f"SCEN-{counter:02d}",
                "title": f"API Contract {a['method']} {a['path']}",
                "category": "api",
                "priority": "high",
                "target_functionality": f"Endpoint {a['path']}",
                "target_file": a.get("file", "app/main.py"),
                "description": f"Validates HTTP status code, schema, and response payload for {a['method']} {a['path']}.",
                "preconditions": "FastAPI test client initialized.",
                "expected_outcome": "HTTP 200/201 response with valid JSON payload structure.",
                "source_references": [{"file": a.get("file", "app/main.py"), "line": a.get("line", 1)}]
            })
            counter += 1

        return {
            "title": "Comprehensive Autonomous Test Plan",
            "strategy_summary": "Systematic multi-tier test plan targeting core logic, edge boundaries, error handling, and API routes.",
            "scenarios": scenarios
        }

    def _expand_inventory_plan(
        self,
        funcs: List[Dict[str, Any]],
        apis: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        scenarios: List[Dict[str, Any]] = []
        counter = 1

        def add(title: str, category: str, priority: str, target: str, file: str,
                description: str, preconditions: str, expected: str,
                refs: List[Dict[str, Any]]) -> None:
            nonlocal counter
            scenarios.append({
                "id": f"SCEN-{counter:04d}",
                "title": title,
                "category": category,
                "priority": priority,
                "target_functionality": target,
                "target_file": file,
                "description": description,
                "preconditions": preconditions,
                "expected_outcome": expected,
                "source_references": refs,
            })
            counter += 1

        for functionality in funcs:
            if functionality.get("category") == "api":
                continue
            target = functionality.get("name", "Detected functionality")
            file = functionality.get("target_file", "main.py")
            refs = [{"file": file}]
            if functionality.get("category") == "frontend_page":
                page = functionality.get("page", target)
                fields = functionality.get("fields", [])
                add(f"{page} renders and supports its primary flow", "functional", "high", target, file,
                    "Verify the discovered page loads and its primary interactive flow is usable.",
                    "Application is running and the page is reachable.",
                    "Page renders without errors and the primary flow completes.", refs)
                for field in fields:
                    name = field.get("name", "field")
                    field_type = field.get("type", "text")
                    constraints = field.get("constraints", {})
                    field_target = f"{page} field {name}"
                    semantic = name.lower().replace("-", "_")
                    if field_type.lower() == "email" or "email" in semantic:
                        valid_values = ["person@example.com"]
                        invalid_values = [
                            ("missing @", "person.example.com"),
                            ("missing local part", "@example.com"),
                            ("missing domain", "person@"),
                            ("embedded whitespace", "person @example.com"),
                        ]
                    elif "name" in semantic:
                        valid_values = ["Alex"]
                        invalid_values = [
                            ("digits", "Alex2"),
                            ("punctuation", "Alex!"),
                        ]
                    elif field_type.lower() in {"number", "range"}:
                        valid_values = ["1"]
                        invalid_values = [("non-numeric text", "not-a-number")]
                    elif field_type.lower() in {"checkbox", "radio"}:
                        valid_values = ["checked"]
                        invalid_values = [("missing selection", "unchecked")]
                    elif field_type.lower() == "select":
                        valid_values = ["first declared option"]
                        invalid_values = [("unknown option", "not-a-declared-option")]
                    else:
                        valid_values = ["Valid text"]
                        invalid_values = [
                            ("whitespace-only input", "   "),
                        ]

                    for label, value in enumerate(valid_values, start=1):
                        add(f"{field_target} accepts valid value {label}", "functional", "high", field_target, file,
                            f"Enter the valid {field_type} value {value!r} in {name}.", "Page is loaded.",
                            "The field accepts valid input and the form remains usable.", refs)
                    if constraints.get("required"):
                        invalid_values.append(("empty required value", ""))
                    else:
                        add(f"{field_target} permits an empty optional value", "functional", "medium", field_target, file,
                            "Leave the optional field empty and submit the form.", "Page is loaded.",
                            "The optional field does not block an otherwise valid submission.", refs)

                    for label, value in invalid_values:
                        add(f"{field_target} rejects {label}", "negative", "high", field_target, file,
                            f"Enter {value!r} ({label}) in {name}.", "Page is loaded.",
                            f"The field rejects or reports the invalid {label} value and prevents invalid submission.", refs)

                    for key, value in constraints.items():
                        if key == "required":
                            continue
                        if key in {"min_length", "max_length", "maxlength"}:
                            try:
                                bound = int(value)
                            except (TypeError, ValueError):
                                continue
                            if key == "min_length":
                                boundary_values = [
                                    (f"one below minimum length {bound}", "x" * max(0, bound - 1), "negative"),
                                    (f"exact minimum length {bound}", "x" * bound, "boundary"),
                                    (f"one above minimum length {bound}", "x" * (bound + 1), "boundary"),
                                ]
                            else:
                                boundary_values = [
                                    (f"one below maximum length {bound}", "x" * max(0, bound - 1), "boundary"),
                                    (f"exact maximum length {bound}", "x" * bound, "boundary"),
                                    (f"one above maximum length {bound}", "x" * (bound + 1), "negative"),
                                ]
                            for label, value_at_boundary, category in boundary_values:
                                add(f"{field_target} tests {label}", category, "high", field_target, file,
                                    f"Submit a value of length {len(value_at_boundary)} against the declared {key}={bound} constraint.",
                                    "Page is loaded.",
                                    f"The declared {key} boundary is handled correctly at {label}.", refs)
                        elif key in {"min", "max"}:
                            try:
                                bound = float(value)
                            except (TypeError, ValueError):
                                continue
                            step = 1 if bound.is_integer() else 0.1
                            for label, boundary_value, category in [
                                (f"just below {key}imum {bound:g}", bound - step, "negative" if key == "min" else "boundary"),
                                (f"exact {key}imum {bound:g}", bound, "boundary"),
                                (f"just above {key}imum {bound:g}", bound + step, "boundary" if key == "min" else "negative"),
                            ]:
                                add(f"{field_target} tests {label}", category, "high", field_target, file,
                                    f"Submit numeric value {boundary_value:g} against the declared {key}={value} constraint.",
                                    "Page is loaded.",
                                    f"The declared numeric {key} boundary is handled correctly.", refs)
                        elif key == "pattern":
                            add(f"{field_target} accepts a value matching its pattern", "functional", "high", field_target, file,
                                f"Submit a value matching the declared pattern {value!r}.", "Page is loaded.",
                                "The matching value is accepted.", refs)
                            add(f"{field_target} rejects a value that violates its pattern", "negative", "high", field_target, file,
                                f"Submit a value that does not match the declared pattern {value!r}.", "Page is loaded.",
                                "The mismatching value is rejected or reported.", refs)
                    add(f"{field_target} safely handles markup-like input", "negative", "medium", field_target, file,
                        "Enter markup and script-like text.", "Page is loaded.",
                        "Input is rendered as text or rejected; it is never executed as markup or script.", refs)
                continue

            add(f"{target} standard behavior", "functional", "high", target, file,
                f"Verify the normal successful behavior of {target}.", "Valid inputs are available.",
                "The operation returns its documented result.", refs)
            add(f"{target} rejects missing input", "negative", "high", target, file,
                f"Invoke {target} with missing required values.", "The operation is callable.",
                "Missing required values are rejected with a controlled validation error.", refs)
            add(f"{target} rejects invalid types", "negative", "high", target, file,
                f"Invoke {target} with values of invalid types.", "The operation is callable.",
                "Invalid types are rejected without an unhandled exception.", refs)
            add(f"{target} lower boundary", "boundary", "medium", target, file,
                f"Exercise zero, empty, and minimum boundary values for {target}.", "The operation is callable.",
                "Minimum boundaries are handled according to the contract.", refs)
            add(f"{target} upper boundary", "boundary", "high", target, file,
                f"Exercise maximum, overflow, and just-over-limit values for {target}.", "The operation is callable.",
                "Maximum boundaries are enforced and no unsafe overflow occurs.", refs)
            add(f"{target} unsafe input handling", "negative", "medium", target, file,
                f"Exercise injection-like and malformed payloads for {target}.", "The operation is callable.",
                "Unsafe input is rejected or safely handled.", refs)

        for api in apis:
            target = f"API {api.get('method', 'GET')} {api.get('path', '/')}"
            file = api.get("file", "app/main.py")
            refs = [{"file": file, "line": api.get("line", 1)}]
            for suffix, category, description, expected in [
                ("success contract", "api", "Send a valid request.", "The endpoint returns its documented success status and schema."),
                ("missing required data", "negative", "Omit required path, query, or body data.", "The endpoint returns a controlled 4xx validation response."),
                ("malformed data", "negative", "Send malformed or wrong-type data.", "The endpoint rejects malformed data without a 5xx error."),
                ("boundary values", "boundary", "Send minimum, maximum, zero, and just-over-limit values.", "Declared limits are enforced."),
                ("security input", "negative", "Send injection-like and unauthorized input.", "The endpoint safely rejects or neutralizes unsafe input."),
            ]:
                add(f"{target} {suffix}", category, "high", target, file, description,
                    "The application is initialized.", expected, refs)

        return scenarios
