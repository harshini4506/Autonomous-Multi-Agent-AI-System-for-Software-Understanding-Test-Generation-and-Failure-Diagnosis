import datetime
from typing import Optional, List, Dict, Any
from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, Text, JSON, ForeignKey, Enum as SQLEnum
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()

class Repository(Base):
    __tablename__ = "repositories"

    id = Column(String(36), primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, default="")
    source_type = Column(String(50), default="zip")  # "zip", "git", "sample"
    source_url = Column(String(1024), default="")
    disk_path = Column(String(1024), nullable=False)
    primary_language = Column(String(50), default="Python")
    detected_frameworks = Column(JSON, default=list)  # list of strings e.g. ["fastapi", "pytest"]
    total_files = Column(Integer, default=0)
    total_lines_of_code = Column(Integer, default=0)
    status = Column(String(50), default="UPLOADED")  # Workflow state
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    files = relationship("RepositoryFile", back_populates="repository", cascade="all, delete-orphan")
    analyses = relationship("RepositoryAnalysis", back_populates="repository", cascade="all, delete-orphan")
    chunks = relationship("KnowledgeChunk", back_populates="repository", cascade="all, delete-orphan")
    relationships = relationship("GraphRelationship", back_populates="repository", cascade="all, delete-orphan")
    test_plans = relationship("TestPlan", back_populates="repository", cascade="all, delete-orphan")
    test_cases = relationship("TestCase", back_populates="repository", cascade="all, delete-orphan")
    executions = relationship("TestExecution", back_populates="repository", cascade="all, delete-orphan")
    experiments = relationship("Experiment", back_populates="repository", cascade="all, delete-orphan")
    audit_events = relationship("AuditEvent", back_populates="repository", cascade="all, delete-orphan")


class RepositoryFile(Base):
    __tablename__ = "repository_files"

    id = Column(String(36), primary_key=True, index=True)
    repository_id = Column(String(36), ForeignKey("repositories.id"), nullable=False, index=True)
    relative_path = Column(String(1024), nullable=False)
    file_type = Column(String(50), default="code")  # code, doc, config, test, other
    language = Column(String(50), default="Python")
    size_bytes = Column(Integer, default=0)
    line_count = Column(Integer, default=0)
    content_hash = Column(String(64), default="")
    is_test_file = Column(Boolean, default=False)
    ast_summary = Column(JSON, default=dict)  # functions, classes, imports, routes
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    repository = relationship("Repository", back_populates="files")


class RepositoryAnalysis(Base):
    __tablename__ = "repository_analyses"

    id = Column(String(36), primary_key=True, index=True)
    repository_id = Column(String(36), ForeignKey("repositories.id"), nullable=False, index=True)
    agent_name = Column(String(100), default="Repository Understanding Agent")
    overview = Column(Text, default="")
    architecture_summary = Column(Text, default="")
    detected_apis = Column(JSON, default=list)  # endpoints, methods, parameters
    detected_functionalities = Column(JSON, default=list)  # identified core capabilities
    detected_test_command = Column(String(255), default="pytest")
    uncertainty_warnings = Column(JSON, default=list)
    status = Column(String(50), default="COMPLETED")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    repository = relationship("Repository", back_populates="analyses")


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"

    id = Column(String(36), primary_key=True, index=True)
    repository_id = Column(String(36), ForeignKey("repositories.id"), nullable=False, index=True)
    file_path = Column(String(1024), nullable=False)
    symbol_name = Column(String(255), default="")  # e.g. function or class name
    start_line = Column(Integer, default=1)
    end_line = Column(Integer, default=1)
    chunk_type = Column(String(50), default="function")  # function, class, doc, module
    content = Column(Text, nullable=False)
    content_hash = Column(String(64), default="")
    embedding_vector = Column(JSON, default=list)  # List of floats for cosine similarity
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    repository = relationship("Repository", back_populates="chunks")


class GraphRelationship(Base):
    __tablename__ = "graph_relationships"

    id = Column(String(36), primary_key=True, index=True)
    repository_id = Column(String(36), ForeignKey("repositories.id"), nullable=False, index=True)
    source_entity = Column(String(512), nullable=False)  # e.g. "app.cart.calculate_total"
    source_type = Column(String(50), default="function")
    relation_type = Column(String(50), nullable=False)  # imports, calls, belongs_to, routes_to, validates, modifies
    target_entity = Column(String(512), nullable=False)
    target_type = Column(String(50), default="function")
    confidence = Column(Float, default=1.0)
    metadata_json = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    repository = relationship("Repository", back_populates="relationships")


class TestPlan(Base):
    __tablename__ = "test_plans"

    id = Column(String(36), primary_key=True, index=True)
    repository_id = Column(String(36), ForeignKey("repositories.id"), nullable=False, index=True)
    title = Column(String(255), default="Automated AI Test Plan")
    strategy_summary = Column(Text, default="")
    scenarios = Column(JSON, default=list)  # list of scenario dicts with requirements and priorities
    approved = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    repository = relationship("Repository", back_populates="test_plans")
    test_cases = relationship("TestCase", back_populates="test_plan")


class TestCase(Base):
    __tablename__ = "test_cases"

    id = Column(String(36), primary_key=True, index=True)
    repository_id = Column(String(36), ForeignKey("repositories.id"), nullable=False, index=True)
    test_plan_id = Column(String(36), ForeignKey("test_plans.id"), nullable=True, index=True)
    name = Column(String(255), nullable=False)
    category = Column(String(50), default="functional")  # functional, negative, boundary, api, regression
    priority = Column(String(20), default="high")  # critical, high, medium, low
    target_functionality = Column(String(255), default="")
    target_file = Column(String(512), default="")
    source_references = Column(JSON, default=list)  # files, lines, citations
    preconditions = Column(Text, default="")
    expected_outcome = Column(Text, default="")
    generated_code = Column(Text, nullable=False)
    file_path = Column(String(1024), default="")  # relative path where test file is saved
    syntax_valid = Column(Boolean, default=True)
    syntax_error = Column(Text, default="")
    is_approved = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    repository = relationship("Repository", back_populates="test_cases")
    test_plan = relationship("TestPlan", back_populates="test_cases")
    results = relationship("TestResult", back_populates="test_case")


class TestExecution(Base):
    __tablename__ = "test_executions"

    id = Column(String(36), primary_key=True, index=True)
    repository_id = Column(String(36), ForeignKey("repositories.id"), nullable=False, index=True)
    run_type = Column(String(50), default="initial")  # initial, retest, verification, regression, benchmark
    status = Column(String(50), default="RUNNING")  # RUNNING, PASSED, FAILED, ERROR, CANCELLED
    duration_seconds = Column(Float, default=0.0)
    total_tests = Column(Integer, default=0)
    passed_tests = Column(Integer, default=0)
    failed_tests = Column(Integer, default=0)
    skipped_tests = Column(Integer, default=0)
    errored_tests = Column(Integer, default=0)
    line_coverage_pct = Column(Float, default=0.0)
    branch_coverage_pct = Column(Float, default=0.0)
    raw_logs = Column(Text, default="")
    coverage_details = Column(JSON, default=dict)
    workspace_path = Column(String(1024), default="")
    exit_code = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    repository = relationship("Repository", back_populates="executions")
    results = relationship("TestResult", back_populates="execution", cascade="all, delete-orphan")
    diagnoses = relationship("FailureDiagnosis", back_populates="execution", cascade="all, delete-orphan")
    verification_runs = relationship("VerificationRun", back_populates="execution", cascade="all, delete-orphan")


class TestResult(Base):
    __tablename__ = "test_results"

    id = Column(String(36), primary_key=True, index=True)
    execution_id = Column(String(36), ForeignKey("test_executions.id"), nullable=False, index=True)
    test_case_id = Column(String(36), ForeignKey("test_cases.id"), nullable=True, index=True)
    test_name = Column(String(255), nullable=False)
    status = Column(String(50), default="PASSED")  # PASSED, FAILED, ERROR, SKIPPED
    duration_seconds = Column(Float, default=0.0)
    stack_trace = Column(Text, default="")
    stdout = Column(Text, default="")
    stderr = Column(Text, default="")
    error_message = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    execution = relationship("TestExecution", back_populates="results")
    test_case = relationship("TestCase", back_populates="results")
    diagnoses = relationship("FailureDiagnosis", back_populates="test_result")


class FailureDiagnosis(Base):
    __tablename__ = "failure_diagnoses"

    id = Column(String(36), primary_key=True, index=True)
    execution_id = Column(String(36), ForeignKey("test_executions.id"), nullable=False, index=True)
    test_result_id = Column(String(36), ForeignKey("test_results.id"), nullable=True, index=True)
    
    # 6 taxonomy classes:
    # 1. potential_application_defect
    # 2. incorrect_test
    # 3. environment_failure
    # 4. test_data_issue
    # 5. flaky_behavior
    # 6. insufficient_evidence
    classification = Column(String(100), nullable=False)
    root_cause = Column(Text, nullable=False)
    confidence_score = Column(Float, default=0.85)  # 0.0 - 1.0 calibrated score
    supporting_evidence = Column(JSON, default=dict)  # cited lines, chunks, logs
    recommended_action = Column(Text, default="")
    suggested_repair_target = Column(String(50), default="test")  # "test" or "application_code"
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    execution = relationship("TestExecution", back_populates="diagnoses")
    test_result = relationship("TestResult", back_populates="diagnoses")
    repair_proposals = relationship("RepairProposal", back_populates="diagnosis", cascade="all, delete-orphan")


class RepairProposal(Base):
    __tablename__ = "repair_proposals"

    id = Column(String(36), primary_key=True, index=True)
    diagnosis_id = Column(String(36), ForeignKey("failure_diagnoses.id"), nullable=False, index=True)
    repair_category = Column(String(50), default="test_repair")  # "test_repair" or "code_fix"
    target_file = Column(String(1024), nullable=False)
    original_code = Column(Text, default="")
    proposed_code = Column(Text, default="")
    unified_diff = Column(Text, nullable=False)
    rationale = Column(Text, nullable=False)
    status = Column(String(50), default="AWAITING_APPROVAL")  # AWAITING_APPROVAL, APPROVED, REJECTED, APPLIED
    safety_checks_passed = Column(Boolean, default=True)
    iteration = Column(Integer, default=1)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    diagnosis = relationship("FailureDiagnosis", back_populates="repair_proposals")
    verification_runs = relationship("VerificationRun", back_populates="repair_proposal", cascade="all, delete-orphan")


class VerificationRun(Base):
    __tablename__ = "verification_runs"

    id = Column(String(36), primary_key=True, index=True)
    repair_proposal_id = Column(String(36), ForeignKey("repair_proposals.id"), nullable=False, index=True)
    execution_id = Column(String(36), ForeignKey("test_executions.id"), nullable=True, index=True)
    status = Column(String(50), default="VERIFIED")  # VERIFIED, UNSUCCESSFUL, INCONCLUSIVE, AWAITING_APPROVAL
    pre_repair_status = Column(String(50), default="FAILED")
    post_repair_status = Column(String(50), default="PASSED")
    regression_detected = Column(Boolean, default=False)
    regression_summary = Column(Text, default="")
    verification_evidence = Column(JSON, default=dict)
    final_recommendation = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    repair_proposal = relationship("RepairProposal", back_populates="verification_runs")
    execution = relationship("TestExecution", back_populates="verification_runs")


class Experiment(Base):
    __tablename__ = "experiments"

    id = Column(String(36), primary_key=True, index=True)
    repository_id = Column(String(36), ForeignKey("repositories.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    # Configurations: A (LLM only), B (LLM+RAG), C (LLM+RAG+Planning), D (Multi-Agent), E (Multi-Agent + Self-Healing)
    configuration = Column(String(50), nullable=False)
    description = Column(Text, default="")
    test_budget = Column(Integer, default=10)
    model_name = Column(String(100), default="mock")
    started_at = Column(DateTime, default=datetime.datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    status = Column(String(50), default="COMPLETED")
    raw_results = Column(JSON, default=dict)

    repository = relationship("Repository", back_populates="experiments")
    metrics = relationship("ExperimentMetric", back_populates="experiment", cascade="all, delete-orphan")


class ExperimentMetric(Base):
    __tablename__ = "experiment_metrics"

    id = Column(String(36), primary_key=True, index=True)
    experiment_id = Column(String(36), ForeignKey("experiments.id"), nullable=False, index=True)
    metric_name = Column(String(100), nullable=False)
    metric_value = Column(Float, nullable=False)
    metric_unit = Column(String(50), default="pct")
    metadata_json = Column(JSON, default=dict)

    experiment = relationship("Experiment", back_populates="metrics")


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id = Column(String(36), primary_key=True, index=True)
    repository_id = Column(String(36), ForeignKey("repositories.id"), nullable=True, index=True)
    agent_name = Column(String(100), default="System")
    action = Column(String(100), nullable=False)
    details = Column(JSON, default=dict)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)

    repository = relationship("Repository", back_populates="audit_events")
