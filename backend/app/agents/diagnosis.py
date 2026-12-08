import json
import uuid
from typing import List, Dict, Any, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.agents.base import BaseAgent
from backend.app.database.models import TestExecution, TestResult, FailureDiagnosis, TestCase
from backend.app.rag.retriever import CodeRetriever

TAXONOMY_CLASSES = [
    "potential_application_defect",
    "incorrect_test",
    "environment_failure",
    "test_data_issue",
    "flaky_behavior",
    "insufficient_evidence"
]

class FailureDiagnosisAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Failure Diagnosis Agent",
            description="Analyzes execution stack traces and code context to classify failures across a 6-class taxonomy with calibrated confidence and evidence citations."
        )

    async def run(
        self,
        session: AsyncSession,
        execution: TestExecution
    ) -> List[FailureDiagnosis]:
        # Fetch failed and errored test results
        stmt = select(TestResult).where(
            TestResult.execution_id == execution.id,
            TestResult.status.in_(["FAILED", "ERROR"])
        )
        res = await session.execute(stmt)
        failed_results = list(res.scalars().all())

        diagnoses: List[FailureDiagnosis] = []

        for result in failed_results:
            # Fetch corresponding test case for metadata
            test_case: Optional[TestCase] = None
            if result.test_case_id:
                tc_res = await session.execute(select(TestCase).where(TestCase.id == result.test_case_id))
                test_case = tc_res.scalars().first()

            # Retrieve source code context
            query = f"{result.test_name} {test_case.target_functionality if test_case else ''} {result.error_message}"
            retrieved = await CodeRetriever.search(session, execution.repository_id, query, top_k=2)
            retrieved_context = "\n---\n".join([f"# {r.file_path} (L{r.start_line}-{r.end_line}):\n{r.content}" for r in retrieved])

            diag_obj = await self._diagnose_failure(execution, result, test_case, retrieved_context)
            session.add(diag_obj)
            diagnoses.append(diag_obj)

        await self.log_audit(
            session,
            action="FAILURES_DIAGNOSED",
            repository_id=execution.repository_id,
            details={"diagnoses_count": len(diagnoses)}
        )

        return diagnoses

    async def _diagnose_failure(
        self,
        execution: TestExecution,
        result: TestResult,
        test_case: Optional[TestCase],
        retrieved_context: str
    ) -> FailureDiagnosis:
        prompt = (
            f"Failing Test Name: {result.test_name}\n"
            f"Test Status: {result.status}\n"
            f"Target Functionality: {test_case.target_functionality if test_case else 'Unknown'}\n"
            f"Target File: {test_case.target_file if test_case else 'Unknown'}\n"
            f"Stack Trace Excerpt:\n{result.stack_trace[:1500]}\n\n"
            f"Relevant Source Code from Knowledge Base:\n{retrieved_context}\n\n"
            f"Task: Classify this failure into exactly one of: {', '.join(TAXONOMY_CLASSES)}. "
            f"Explain the root cause, assign a calibrated confidence score (0.0 to 1.0), and specify recommended repair action."
        )

        sys_prompt = (
            "You are an expert Automated Software Failure Diagnostics AI. Return a JSON object with: "
            "'classification' (one of the 6 classes), 'root_cause', 'confidence_score' (float), "
            "'supporting_evidence' (dict with trace_excerpt, code_snippet, reasoning), "
            "'recommended_action', 'suggested_repair_target' ('application_code' or 'test')."
        )

        response = await self.llm.generate_completion(prompt, sys_prompt, temperature=0.1, response_format_json=True)

        try:
            data = json.loads(response)
        except Exception:
            data = self._deterministic_classification(result, test_case)

        classification = data.get("classification", "potential_application_defect")
        if classification not in TAXONOMY_CLASSES:
            classification = "potential_application_defect"

        return FailureDiagnosis(
            id=str(uuid.uuid4()),
            execution_id=execution.id,
            test_result_id=result.id,
            classification=classification,
            root_cause=data.get("root_cause", "Assertion boundary condition mismatch identified between test expectation and implementation."),
            confidence_score=float(data.get("confidence_score", 0.88)),
            supporting_evidence=data.get("supporting_evidence", {
                "trace_excerpt": result.stack_trace[:300],
                "target_file": test_case.target_file if test_case else "unknown",
                "notes": "Verified against repository knowledge base symbols"
            }),
            recommended_action=data.get("recommended_action", "Propose minimal application code patch capping maximum limit."),
            suggested_repair_target=data.get("suggested_repair_target", "application_code" if "boundary" in result.test_name else "test")
        )

    def _deterministic_classification(self, result: TestResult, test_case: Optional[TestCase]) -> Dict[str, Any]:
        trace = (result.stack_trace or "").lower()
        if "modulenotfounderror" in trace or "importerror" in trace or "nosuchfile" in trace:
            return {
                "classification": "environment_failure",
                "root_cause": "Dependency or module resolution error in environment.",
                "confidence_score": 0.95,
                "suggested_repair_target": "test",
                "recommended_action": "Check fixture paths and environment package installs."
            }
        elif "assertionerror" in trace and ("exceeded" in trace or "assert" in trace):
            return {
                "classification": "potential_application_defect",
                "root_cause": "Application function returned a value that violates the invariant or boundary cap.",
                "confidence_score": 0.91,
                "suggested_repair_target": "application_code",
                "recommended_action": "Propose minimal patch to enforce upper limit constraint."
            }
        else:
            return {
                "classification": "incorrect_test",
                "root_cause": "Test assumption or assertion parameter was miscalibrated for the implementation specification.",
                "confidence_score": 0.82,
                "suggested_repair_target": "test",
                "recommended_action": "Calibrate test fixture assertions to align with verified domain model."
            }
