from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, ConfigDict
import datetime

# --- Repository Schemas ---
class RepositoryCreate(BaseModel):
    name: str
    description: Optional[str] = ""

class RepositoryImportGit(BaseModel):
    name: str
    git_url: str
    branch: Optional[str] = "main"

class RepositoryResponse(BaseModel):
    id: str
    name: str
    description: str
    source_type: str
    source_url: str
    disk_path: str
    primary_language: str
    detected_frameworks: List[str]
    total_files: int
    total_lines_of_code: int
    status: str
    created_at: datetime.datetime
    updated_at: datetime.datetime

    model_config = ConfigDict(from_attributes=True)

class RepositoryFileResponse(BaseModel):
    id: str
    repository_id: str
    relative_path: str
    file_type: str
    language: str
    size_bytes: int
    line_count: int
    is_test_file: bool
    ast_summary: Dict[str, Any]
    content: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)

class RepositoryAnalysisResponse(BaseModel):
    id: str
    repository_id: str
    agent_name: str
    overview: str
    architecture_summary: str
    detected_apis: List[Dict[str, Any]]
    detected_functionalities: List[Dict[str, Any]]
    detected_test_command: str
    uncertainty_warnings: List[str]
    status: str

    model_config = ConfigDict(from_attributes=True)

# --- Knowledge & Graph Schemas ---
class KnowledgeChunkResponse(BaseModel):
    id: str
    file_path: str
    symbol_name: str
    start_line: int
    end_line: int
    chunk_type: str
    content: str

    model_config = ConfigDict(from_attributes=True)

class KnowledgeSearchRequest(BaseModel):
    query: str
    top_k: int = 5
    filter_type: Optional[str] = None

class KnowledgeSearchResult(BaseModel):
    chunk_id: str
    file_path: str
    symbol_name: str
    start_line: int
    end_line: int
    content: str
    similarity_score: float

class GraphNode(BaseModel):
    id: str
    label: str
    type: str  # file, function, class, api, test
    details: Dict[str, Any] = Field(default_factory=dict)

class GraphEdge(BaseModel):
    source: str
    target: str
    relation: str  # imports, calls, belongs_to, routes_to, validates, modifies
    confidence: float = 1.0

class KnowledgeGraphResponse(BaseModel):
    nodes: List[GraphNode]
    edges: List[GraphEdge]

# --- Planning & Generation Schemas ---
class ScenarioSchema(BaseModel):
    id: str
    title: str
    category: str  # functional, negative, boundary, api, regression
    priority: str  # critical, high, medium, low
    target_functionality: str
    target_file: str
    description: str
    preconditions: str
    expected_outcome: str
    source_references: List[Dict[str, Any]] = Field(default_factory=list)

class TestPlanResponse(BaseModel):
    id: str
    repository_id: str
    title: str
    strategy_summary: str
    scenarios: List[ScenarioSchema]
    approved: bool
    created_at: datetime.datetime

    model_config = ConfigDict(from_attributes=True)

class TestPlanApproval(BaseModel):
    approved: bool

class TestCaseResponse(BaseModel):
    id: str
    repository_id: str
    test_plan_id: Optional[str] = None
    name: str
    category: str
    priority: str
    target_functionality: str
    target_file: str
    source_references: List[Dict[str, Any]]
    preconditions: str
    expected_outcome: str
    generated_code: str
    file_path: str
    syntax_valid: bool
    syntax_error: str
    is_approved: bool

    model_config = ConfigDict(from_attributes=True)

class TestCaseSummaryResponse(BaseModel):
    id: str
    name: str
    category: str
    target_functionality: str
    target_file: str
    preconditions: str
    expected_outcome: str

    model_config = ConfigDict(from_attributes=True)

class TestCaseApproval(BaseModel):
    is_approved: bool

# --- Execution Schemas ---
class ExecutionStartRequest(BaseModel):
    run_type: str = "initial"  # initial, retest, verification, regression
    selected_test_ids: Optional[List[str]] = None

class PipelineRunRequest(BaseModel):
    auto_approve_repairs: bool = False

class TestResultResponse(BaseModel):
    id: str
    execution_id: str
    test_case_id: Optional[str] = None
    test_name: str
    status: str  # PASSED, FAILED, ERROR, SKIPPED
    duration_seconds: float
    stack_trace: str
    stdout: str
    stderr: str
    error_message: str
    test_case: Optional[TestCaseSummaryResponse] = None

    model_config = ConfigDict(from_attributes=True)

class TestExecutionResponse(BaseModel):
    id: str
    repository_id: str
    run_type: str
    status: str
    duration_seconds: float
    total_tests: int
    passed_tests: int
    failed_tests: int
    skipped_tests: int
    errored_tests: int
    line_coverage_pct: float
    branch_coverage_pct: float
    raw_logs: str
    coverage_details: Dict[str, Any]
    exit_code: int
    created_at: datetime.datetime
    results: List[TestResultResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)

# --- Failure Diagnosis Schemas ---
class FailureDiagnosisResponse(BaseModel):
    id: str
    execution_id: str
    test_result_id: Optional[str] = None
    classification: str
    root_cause: str
    confidence_score: float
    supporting_evidence: Dict[str, Any]
    recommended_action: str
    suggested_repair_target: str
    created_at: datetime.datetime

    model_config = ConfigDict(from_attributes=True)

# --- Repair & Verification Schemas ---
class RepairProposalResponse(BaseModel):
    id: str
    diagnosis_id: str
    repair_category: str
    target_file: str
    original_code: str
    proposed_code: str
    unified_diff: str
    rationale: str
    status: str
    safety_checks_passed: bool
    iteration: int
    created_at: datetime.datetime

    model_config = ConfigDict(from_attributes=True)

class RepairApprovalRequest(BaseModel):
    approved: bool
    apply_to_workspace: bool = True

class VerificationRunResponse(BaseModel):
    id: str
    repair_proposal_id: str
    execution_id: Optional[str] = None
    status: str  # VERIFIED, UNSUCCESSFUL, INCONCLUSIVE, AWAITING_APPROVAL
    pre_repair_status: str
    post_repair_status: str
    regression_detected: bool
    regression_summary: str
    verification_evidence: Dict[str, Any]
    final_recommendation: str
    created_at: datetime.datetime

    model_config = ConfigDict(from_attributes=True)

# --- Benchmarking Schemas ---
class BenchmarkRunRequest(BaseModel):
    configurations: List[str] = ["A", "B", "C", "D", "E"]
    test_budget: int = 10
    inject_mutations: bool = True

class MetricResult(BaseModel):
    metric_name: str
    value: float
    unit: str

class ExperimentResultResponse(BaseModel):
    id: str
    repository_id: str
    name: str
    configuration: str
    status: str
    metrics: List[MetricResult]
    raw_results: Dict[str, Any]

class ResearchReportResponse(BaseModel):
    generated_at: str
    repository_name: str
    configurations_evaluated: List[str]
    summary_table: List[Dict[str, Any]]
    insights: List[str]
    limitations: List[str]
    mutation_detection_analysis: Dict[str, Any]
    export_json_url: str
    export_csv_url: str

# --- Settings Schemas ---
class SettingsSchema(BaseModel):
    llm_provider: str
    openai_model: str
    has_openai_key: bool
    anthropic_model: str
    has_anthropic_key: bool
    ollama_base_url: str
    ollama_model: str
    custom_api_base: str
    custom_model: str
    has_custom_key: bool
    test_timeout_seconds: int
    max_repair_iterations: int
    isolation_mode: str

class SettingsUpdateSchema(BaseModel):
    llm_provider: Optional[str] = None
    openai_api_key: Optional[str] = None
    openai_model: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    anthropic_model: Optional[str] = None
    ollama_base_url: Optional[str] = None
    ollama_model: Optional[str] = None
    custom_api_base: Optional[str] = None
    custom_api_key: Optional[str] = None
    custom_model: Optional[str] = None
    test_timeout_seconds: Optional[int] = None
    max_repair_iterations: Optional[int] = None
