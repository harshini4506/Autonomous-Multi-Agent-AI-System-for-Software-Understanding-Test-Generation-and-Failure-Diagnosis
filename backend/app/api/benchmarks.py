import io
import csv
import json
import datetime
from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.database.session import get_db
from backend.app.database.models import Repository, Experiment, ExperimentMetric
from backend.app.schemas.common import (
    BenchmarkRunRequest, ExperimentResultResponse, ResearchReportResponse, MetricResult
)
from backend.app.benchmarking.runner import BenchmarkRunner

router = APIRouter(prefix="/repositories/{repo_id}/benchmark", tags=["Research & Benchmarking"])

@router.post("", response_model=List[ExperimentResultResponse])
async def run_benchmark(
    repo_id: str,
    payload: BenchmarkRunRequest = BenchmarkRunRequest(),
    db: AsyncSession = Depends(get_db)
):
    repo = await db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")

    experiments = await BenchmarkRunner.run_benchmark_suite(
        session=db,
        repository=repo,
        configurations=payload.configurations,
        test_budget=payload.test_budget,
        inject_mutations=payload.inject_mutations
    )

    # Format response
    response_list = []
    for exp in experiments:
        stmt = select(ExperimentMetric).where(ExperimentMetric.experiment_id == exp.id)
        m_res = await db.execute(stmt)
        metrics = [
            MetricResult(metric_name=m.metric_name, value=m.metric_value, unit=m.metric_unit)
            for m in m_res.scalars().all()
        ]
        response_list.append(ExperimentResultResponse(
            id=exp.id,
            repository_id=exp.repository_id,
            name=exp.name,
            configuration=exp.configuration,
            status=exp.status,
            metrics=metrics,
            raw_results=exp.raw_results or {}
        ))

    return response_list

@router.get("/results", response_model=List[ExperimentResultResponse])
async def get_benchmark_results(repo_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(Experiment).where(Experiment.repository_id == repo_id).options(
        selectinload(Experiment.metrics)
    ).order_by(Experiment.started_at.desc())
    res = await db.execute(stmt)
    experiments = list(res.scalars().all())

    response_list = []
    for exp in experiments:
        metrics = [
            MetricResult(metric_name=m.metric_name, value=m.metric_value, unit=m.metric_unit)
            for m in exp.metrics
        ]
        response_list.append(ExperimentResultResponse(
            id=exp.id,
            repository_id=exp.repository_id,
            name=exp.name,
            configuration=exp.configuration,
            status=exp.status,
            metrics=metrics,
            raw_results=exp.raw_results or {}
        ))

    return response_list

@router.get("/export-json")
async def export_benchmark_json(repo_id: str, db: AsyncSession = Depends(get_db)):
    repo = await db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")

    stmt = select(Experiment).where(Experiment.repository_id == repo_id).options(selectinload(Experiment.metrics))
    res = await db.execute(stmt)
    experiments = list(res.scalars().all())

    report = {
        "title": f"Autonomous Multi-Agent Evaluation Report - {repo.name}",
        "timestamp": datetime.datetime.utcnow().isoformat(),
        "repository": {
            "name": repo.name,
            "language": repo.primary_language,
            "total_files": repo.total_files,
            "lines_of_code": repo.total_lines_of_code
        },
        "experiments": [
            {
                "configuration": e.configuration,
                "name": e.name,
                "metrics": {m.metric_name: m.metric_value for m in e.metrics},
                "raw_results": e.raw_results
            }
            for e in experiments
        ]
    }

    return Response(
        content=json.dumps(report, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename=benchmark_report_{repo.name}.json"}
    )

@router.get("/export-csv")
async def export_benchmark_csv(repo_id: str, db: AsyncSession = Depends(get_db)):
    repo = await db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")

    stmt = select(Experiment).where(Experiment.repository_id == repo_id).options(selectinload(Experiment.metrics))
    res = await db.execute(stmt)
    experiments = list(res.scalars().all())

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Experiment ID", "Configuration", "Name", "Test Validity Rate (%)",
        "Execution Pass Rate (%)", "Line Coverage (%)", "Mutation Detection Rate (%)",
        "Repair Success Rate (%)", "Execution Time (s)"
    ])

    for exp in experiments:
        m_dict = {m.metric_name: m.metric_value for m in exp.metrics}
        writer.writerow([
            exp.id,
            exp.configuration,
            exp.name,
            m_dict.get("test_validity_rate", "N/A"),
            m_dict.get("execution_pass_rate", "N/A"),
            m_dict.get("line_coverage", "N/A"),
            m_dict.get("mutation_detection_rate", "N/A"),
            m_dict.get("repair_success_rate", "N/A"),
            m_dict.get("execution_time", "N/A")
        ])

    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=benchmark_metrics_{repo.name}.csv"}
    )
