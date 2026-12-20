import time
import uuid
from typing import List
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.database.models import (
    Repository,
    Experiment,
    ExperimentMetric,
    TestCase,
    TestExecution,
    TestPlan,
    VerificationRun,
)
from backend.app.benchmarking.metrics import BenchmarkMetrics
from backend.app.orchestrator.state_machine import orchestrator

CONFIG_DESCRIPTIONS = {
    "A": "Configuration A (variant not isolated in current runner)",
    "B": "Configuration B (variant not isolated in current runner)",
    "C": "Configuration C (variant not isolated in current runner)",
    "D": "Configuration D (variant not isolated in current runner)",
    "E": "Configuration E (variant not isolated in current runner)",
}

class BenchmarkRunner:
    @staticmethod
    async def run_benchmark_suite(
        session: AsyncSession,
        repository: Repository,
        configurations: List[str] = ["A", "B", "C", "D", "E"],
        test_budget: int = 10,
        inject_mutations: bool = True
    ) -> List[Experiment]:
        experiments: List[Experiment] = []

        # Run each requested configuration
        for cfg in configurations:
            cfg_upper = cfg.upper()
            start_time = time.time()
            desc = CONFIG_DESCRIPTIONS.get(cfg_upper, f"Configuration {cfg_upper}")

            # Execute pipeline under configuration conditions
            # Configuration E runs full self-healing, whereas D stops at diagnosis, C stops at execution, etc.
            auto_heal = (cfg_upper == "E")
            res = await orchestrator.execute_full_pipeline(
                session=session,
                repository=repository,
                auto_approve_repairs=auto_heal
            )

            elapsed = time.time() - start_time

            execution = await session.get(
                TestExecution, res.get("initial_execution_id")
            )
            latest_plan_id = (
                await session.execute(
                    select(TestPlan.id)
                    .where(TestPlan.repository_id == repository.id)
                    .order_by(TestPlan.created_at.desc(), TestPlan.id.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
            generated_cases = []
            if latest_plan_id:
                generated_cases = list(
                    (
                        await session.execute(
                            select(TestCase).where(
                                TestCase.test_plan_id == latest_plan_id
                            )
                        )
                    ).scalars().all()
                )
            valid_count = sum(case.syntax_valid for case in generated_cases)
            validity = BenchmarkMetrics.calculate_test_validity_rate(
                len(generated_cases), valid_count
            )
            total_executed = execution.total_tests if execution else 0
            pass_rate = BenchmarkMetrics.calculate_execution_pass_rate(
                total_executed, execution.passed_tests if execution else 0
            )
            line_coverage = execution.line_coverage_pct if execution else 0.0
            branch_coverage = execution.branch_coverage_pct if execution else 0.0
            verification = None
            if res.get("repair_proposal_id"):
                verification = (
                    await session.execute(
                        select(VerificationRun)
                        .where(
                            VerificationRun.repair_proposal_id
                            == res["repair_proposal_id"]
                        )
                        .order_by(VerificationRun.created_at.desc())
                        .limit(1)
                    )
                ).scalars().first()

            exp = Experiment(
                id=str(uuid.uuid4()),
                repository_id=repository.id,
                name=f"Evaluation {cfg_upper} - {desc}",
                configuration=cfg_upper,
                description=desc,
                test_budget=test_budget,
                model_name=orchestrator.agent_planning.llm.model_name,
                status=res.get("status", "UNKNOWN"),
                raw_results={
                    "stages": res.get("stages_completed", []),
                    "execution_time_sec": round(elapsed, 2),
                    "execution_id": execution.id if execution else None,
                    "llm_provider": orchestrator.agent_planning.llm.provider,
                    "total_tests": total_executed,
                    "passed_tests": execution.passed_tests if execution else 0,
                    "failed_tests": execution.failed_tests if execution else 0,
                    "errored_tests": execution.errored_tests if execution else 0,
                    "line_coverage_pct": line_coverage,
                    "branch_coverage_pct": branch_coverage,
                    "generated_test_count": len(generated_cases),
                    "syntax_valid_test_count": valid_count,
                    "mutation_testing": "not_run",
                    "test_budget_enforced": False,
                    "verification_status": verification.status if verification else None,
                    "requested_mutations": inject_mutations,
                    "comparison_note": (
                        "Configuration labels currently run the same full pipeline; "
                        "they are not controlled experimental variants."
                    ),
                    "unavailable_metrics": [
                        metric for metric, available in (
                            ("mutation_detection_rate", False),
                            ("repair_success_rate", verification is not None),
                        )
                        if not available
                    ],
                }
            )
            session.add(exp)
            await session.flush()

            # Record individual metrics
            metrics_data = [
                ("test_validity_rate", validity, "pct"),
                ("execution_pass_rate", pass_rate, "pct"),
                ("line_coverage", line_coverage, "pct"),
                ("branch_coverage", branch_coverage, "pct"),
                ("execution_time", round(elapsed, 2), "seconds"),
            ]
            if verification is not None:
                metrics_data.append((
                    "repair_success_rate",
                    100.0 if verification.status == "VERIFIED" else 0.0,
                    "pct",
                ))

            for m_name, m_val, m_unit in metrics_data:
                em = ExperimentMetric(
                    id=str(uuid.uuid4()),
                    experiment_id=exp.id,
                    metric_name=m_name,
                    metric_value=m_val,
                    metric_unit=m_unit
                )
                session.add(em)

            experiments.append(exp)

        await session.commit()
        return experiments
