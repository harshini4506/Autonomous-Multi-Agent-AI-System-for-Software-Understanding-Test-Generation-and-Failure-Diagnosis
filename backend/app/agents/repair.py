import ast
import difflib
import os
import re
import uuid
import json
from pathlib import Path
from typing import Optional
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

        stmt = select(TestResult).where(TestResult.id == diagnosis.test_result_id)
        res = await session.execute(stmt)
        test_result = res.scalars().first()

        test_case = None
        if test_result and test_result.test_case_id:
            tc_stmt = select(TestCase).where(TestCase.id == test_result.test_case_id)
            tc_res = await session.execute(tc_stmt)
            test_case = tc_res.scalars().first()

        target_file_rel = self._resolve_target_file(
            workspace_dir, diagnosis, test_result, test_case, repair_cat
        )
        target_file_abs = (workspace_dir / target_file_rel).resolve()
        original_content = target_file_abs.read_text(
            encoding="utf-8", errors="replace"
        )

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

    @staticmethod
    def _resolve_target_file(
        workspace_dir: Path,
        diagnosis: FailureDiagnosis,
        test_result: Optional[TestResult],
        test_case: Optional[TestCase],
        repair_cat: str,
    ) -> str:
        candidates = []
        if test_case:
            candidates.append(
                test_case.target_file if repair_cat == "code_fix" else test_case.file_path
            )

        evidence = diagnosis.supporting_evidence
        if isinstance(evidence, dict):
            for key in ("target_file", "file_path", "source_file"):
                value = evidence.get(key)
                if isinstance(value, str):
                    candidates.append(value)

        for raw_path in re.findall(
            r"""File ["']([^"']+\.py)["']""",
            test_result.stack_trace if test_result else "",
        ):
            candidate_path = Path(raw_path)
            if not candidate_path.is_absolute():
                candidate_path = workspace_dir / candidate_path
            try:
                resolved_path = candidate_path.resolve()
                if not SecuritySandbox.is_safe_subpath(workspace_dir, resolved_path):
                    continue
                relative_path = resolved_path.relative_to(workspace_dir).as_posix()
            except (OSError, ValueError):
                continue

            parts = {part.lower() for part in Path(relative_path).parts}
            is_test_file = "tests" in parts or Path(relative_path).name.lower().startswith("test_")
            if (repair_cat == "test_repair") == is_test_file:
                candidates.append(relative_path)

        for candidate in candidates:
            if not candidate:
                continue
            candidate_path = (workspace_dir / candidate).resolve()
            if (
                SecuritySandbox.is_safe_subpath(workspace_dir, candidate_path)
                and candidate_path.is_file()
                and candidate_path.suffix == ".py"
            ):
                return candidate_path.relative_to(workspace_dir).as_posix()

        raise ValueError(
            "Could not identify a safe Python repair target from the failing test "
            "and its evidence. No patch was generated."
        )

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

    @staticmethod
    def promote_verified_patch(
        repository_path: str,
        workspace_path: str,
        proposal: RepairProposal,
    ) -> str:
        repository_root = Path(repository_path).resolve()
        workspace_root = Path(workspace_path).resolve()
        repository_target = (repository_root / proposal.target_file).resolve()
        workspace_target = (workspace_root / proposal.target_file).resolve()
        if not SecuritySandbox.is_safe_subpath(repository_root, repository_target):
            raise ValueError("Target patch file escapes the imported repository")
        if not SecuritySandbox.is_safe_subpath(workspace_root, workspace_target):
            raise ValueError("Target patch file escapes the verified workspace")
        if not proposal.safety_checks_passed or not RepairAgent._ast_patch_is_safe(
            proposal.original_code, proposal.proposed_code, proposal.repair_category
        ):
            raise ValueError("Patch failed apply-time AST safety checks")
        if not repository_target.is_file() or not workspace_target.is_file():
            raise ValueError("Verified patch target is missing from the repository or workspace")
        if workspace_target.read_text(encoding="utf-8", errors="replace") != proposal.proposed_code:
            raise ValueError("Verified workspace no longer contains the proposed patch")

        current_code = repository_target.read_text(
            encoding="utf-8", errors="replace"
        )
        if current_code == proposal.proposed_code:
            return repository_target.relative_to(repository_root).as_posix()
        if current_code != proposal.original_code:
            raise ValueError(
                "Repository target changed after the proposal was created; "
                "the approved patch was not promoted."
            )

        temporary_target = repository_target.with_name(
            f".{repository_target.name}.{uuid.uuid4().hex}.tmp"
        )
        try:
            temporary_target.write_text(proposal.proposed_code, encoding="utf-8")
            os.replace(temporary_target, repository_target)
        finally:
            if temporary_target.exists():
                temporary_target.unlink()
        return repository_target.relative_to(repository_root).as_posix()
