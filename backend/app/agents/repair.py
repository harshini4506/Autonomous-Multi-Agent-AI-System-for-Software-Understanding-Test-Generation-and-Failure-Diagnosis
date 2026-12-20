import ast
import difflib
import uuid
import json
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.agents.base import BaseAgent
from backend.app.database.models import FailureDiagnosis, RepairProposal, TestCase, TestResult
from backend.app.security.sandbox import SecuritySandbox

class RepairAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Repair Agent",
            description="Generates minimal, non-destructive test repairs and application code patches formatted as unified diffs."
        )

    async def run(
        self,
        session: AsyncSession,
        diagnosis: FailureDiagnosis,
        workspace_path: str
    ) -> RepairProposal:
        workspace_dir = Path(workspace_path).resolve()
        repair_cat = "code_fix" if diagnosis.suggested_repair_target == "application_code" else "test_repair"

        # Determine target file
        target_file_rel = ""
        original_content = ""

        # Fetch test result
        stmt = select(TestResult).where(TestResult.id == diagnosis.test_result_id)
        res = await session.execute(stmt)
        test_result = res.scalars().first()

        test_case = None
        if test_result and test_result.test_case_id:
            tc_stmt = select(TestCase).where(TestCase.id == test_result.test_case_id)
            tc_res = await session.execute(tc_stmt)
            test_case = tc_res.scalars().first()

        if repair_cat == "code_fix" and test_case and test_case.target_file:
            target_file_rel = test_case.target_file
        elif test_case and test_case.file_path:
            target_file_rel = test_case.file_path
        else:
            target_file_rel = "app/services/discount_service.py"

        target_file_abs = workspace_dir / target_file_rel

        if target_file_abs.exists():
            original_content = target_file_abs.read_text(encoding="utf-8", errors="replace")
        else:
            # Fallback search in workspace
            matches = list(workspace_dir.glob(f"**/{Path(target_file_rel).name}"))
            if matches:
                target_file_abs = matches[0]
                original_content = target_file_abs.read_text(encoding="utf-8", errors="replace")
                target_file_rel = target_file_abs.relative_to(workspace_dir).as_posix()

        # Generate patch via LLM or deterministic rule-based repair
        proposed_content, rationale = await self._generate_patch(
            diagnosis, original_content, target_file_rel, repair_cat
        )

        # Safety verification on patch:
        # 1. Do NOT disable assertions
        # 2. Must not be empty or identical
        safety_passed = (
            proposed_content != original_content
            and self._ast_patch_is_safe(original_content, proposed_content, repair_cat)
        )
        if "assert False" in proposed_content or "pass  # disabled" in proposed_content:
            safety_passed = False
            rationale += " [WARNING: Repair attempt rejected due to assertion disabling policy]"
        if not safety_passed:
            rationale += " [WARNING: No valid, AST-safe patch was produced]"

        # Generate clean unified diff
        orig_lines = original_content.splitlines(keepends=True)
        prop_lines = proposed_content.splitlines(keepends=True)
        diff_lines = list(difflib.unified_diff(
            orig_lines,
            prop_lines,
            fromfile=f"a/{target_file_rel}",
            tofile=f"b/{target_file_rel}",
            lineterm=""
        ))
        unified_diff = "\n".join(diff_lines)
        if not unified_diff:
            unified_diff = f"# No textual changes required for {target_file_rel}"

        proposal = RepairProposal(
            id=str(uuid.uuid4()),
            diagnosis_id=diagnosis.id,
            repair_category=repair_cat,
            target_file=target_file_rel,
            original_code=original_content,
            proposed_code=proposed_content,
            unified_diff=unified_diff,
            rationale=rationale,
            status="AWAITING_APPROVAL",  # Requires user approval before permanent merge
            safety_checks_passed=safety_passed,
            iteration=1
        )
        session.add(proposal)

        await self.log_audit(
            session,
            action="REPAIR_PROPOSAL_GENERATED",
            repository_id=None,
            details={
                "proposal_id": proposal.id,
                "target_file": target_file_rel,
                "category": repair_cat,
                "safety_passed": safety_passed
            }
        )

        return proposal

    async def _generate_patch(
        self,
        diagnosis: FailureDiagnosis,
        original_code: str,
        target_file: str,
        repair_cat: str
    ) -> tuple[str, str]:
        # Context prompt
        prompt = (
            f"Target File: {target_file}\n"
            f"Repair Category: {repair_cat}\n"
            f"Diagnosis Root Cause: {diagnosis.root_cause}\n"
            f"Recommended Action: {diagnosis.recommended_action}\n"
            f"Original Source Code:\n```python\n{original_code}\n```\n\n"
            f"Task: Provide the full updated file content applying the minimal fix. "
            f"Do not weaken or delete assertions. Explain the rationale."
        )
        sys_prompt = "You are an Automated Software Repair Agent. Respond in JSON format with 'proposed_code' and 'rationale'."

        try:
            resp = await self.generate_completion(prompt, sys_prompt, temperature=0.1, response_format_json=True)
            if self.llm.last_call_metrics.get("output_path") == "fallback":
                provider = self.llm.last_call_metrics.get("provider", "unknown")
                return original_code, (
                    f"Provider '{provider}' returned a simulated fallback, not a repair "
                    "patch. Configure a live LLM provider and regenerate the proposal."
                )
            data = json.loads(resp)
            proposed_code = data.get("proposed_code", "")
            rationale = str(data.get("rationale") or "")
            if (
                isinstance(proposed_code, str)
                and proposed_code
                and proposed_code != original_code
            ):
                return proposed_code, rationale
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            return original_code, f"LLM repair response was invalid: {exc}"

        return original_code, "LLM did not return a proposed code change."

    @staticmethod
    def _ast_patch_is_safe(
        original_code: str,
        proposed_code: str,
        repair_category: str,
    ) -> bool:
        try:
            original_tree = ast.parse(original_code) if original_code.strip() else ast.Module(body=[], type_ignores=[])
            proposed_tree = ast.parse(proposed_code)
        except SyntaxError:
            return False

        forbidden_imports = {
            "subprocess", "socket", "requests", "httpx", "urllib",
            "ftplib", "telnetlib",
        }
        forbidden_calls = {"eval", "exec", "compile", "__import__", "system", "popen"}

        def imports(tree):
            names = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names.update(alias.name.split(".")[0] for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names.add(node.module.split(".")[0])
            return names

        if (imports(proposed_tree) - imports(original_tree)) & forbidden_imports:
            return False

        def dangerous_calls(tree):
            return {
                node.func.id if isinstance(node.func, ast.Name)
                else node.func.attr if isinstance(node.func, ast.Attribute)
                else ""
                for node in ast.walk(tree)
                if isinstance(node, ast.Call)
            } & forbidden_calls

        if dangerous_calls(proposed_tree) - dangerous_calls(original_tree):
            return False
        if repair_category == "test_repair":
            old_assertions = sum(isinstance(node, ast.Assert) for node in ast.walk(original_tree))
            new_assertions = sum(isinstance(node, ast.Assert) for node in ast.walk(proposed_tree))
            if new_assertions < old_assertions:
                return False
        return True

    @staticmethod
    def apply_patch_to_workspace(workspace_path: str, proposal: RepairProposal) -> bool:
        """
        Applies approved repair patch strictly inside the designated disposable workspace.
        """
        workspace_dir = Path(workspace_path).resolve()
        target_file = workspace_dir / proposal.target_file
        if not SecuritySandbox.is_safe_subpath(workspace_dir, target_file):
            raise ValueError("Target patch file escapes workspace boundary")
        if not proposal.safety_checks_passed or not RepairAgent._ast_patch_is_safe(
            proposal.original_code, proposal.proposed_code, proposal.repair_category
        ):
            raise ValueError("Patch failed apply-time AST safety checks")

        if not target_file.is_file():
            raise ValueError("Patch target does not exist in the isolated workspace")
        current_code = target_file.read_text(
            encoding="utf-8", errors="replace"
        )
        if current_code != proposal.original_code:
            raise ValueError("Patch target changed after the proposal was generated")

        target_file.write_text(proposal.proposed_code, encoding="utf-8")
        proposal.status = "APPLIED"
        return True
