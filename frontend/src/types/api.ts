export interface Repository {
  id: string;
  name: string;
  description: string;
  source_type: string;
  source_url: string;
  disk_path: string;
  primary_language: string;
  detected_frameworks: string[];
  total_files: number;
  total_lines_of_code: number;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface RepositoryFile {
  id: string;
  repository_id: string;
  relative_path: string;
  file_type: string;
  language: string;
  size_bytes: number;
  line_count: number;
  is_test_file: boolean;
  ast_summary: {
    functions?: Array<{ name: string; start_line: number; end_line: number; docstring?: string }>;
    classes?: Array<{ name: string; start_line: number; end_line: number; methods?: string[] }>;
    imports?: string[];
    routes?: Array<{ path: string; method: string; handler: string }>;
  };
  content?: string;
}

export interface RepositoryAnalysis {
  id: string;
  repository_id: string;
  agent_name: string;
  overview: string;
  architecture_summary: string;
  detected_apis: Array<{ path: string; method: string; handler: string; file: string; line: number }>;
  detected_functionalities: Array<{ name: string; description: string; target_file: string; category: string }>;
  detected_test_command: string;
  uncertainty_warnings: string[];
  status: string;
}

export interface GraphNode {
  id: string;
  label: string;
  type: string;
  details?: Record<string, any>;
}

export interface GraphEdge {
  source: string;
  target: string;
  relation: string;
  confidence: number;
}

export interface KnowledgeGraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface KnowledgeChunk {
  id: string;
  file_path: string;
  symbol_name: string;
  start_line: number;
  end_line: number;
  chunk_type: string;
  content: string;
}

export interface Scenario {
  id: string;
  title: string;
  category: string;
  priority: string;
  target_functionality: string;
  target_file: string;
  description: string;
  preconditions: string;
  expected_outcome: string;
  checks?: Array<{ call?: string; expect?: string; source?: string }>;
  source_references?: Array<Record<string, any>>;
}

export interface TestPlan {
  id: string;
  repository_id: string;
  title: string;
  strategy_summary: string;
  scenarios: Scenario[];
  approved: boolean;
  created_at: string;
}

export interface TestCase {
  id: string;
  repository_id: string;
  test_plan_id?: string;
  name: string;
  category: string;
  priority: string;
  target_functionality: string;
  target_file: string;
  source_references: Array<Record<string, any>>;
  preconditions: string;
  expected_outcome: string;
  generated_code: string;
  file_path: string;
  syntax_valid: boolean;
  syntax_error: string;
  is_approved: boolean;
}

export interface TestResult {
  id: string;
  execution_id: string;
  test_case_id?: string;
  test_name: string;
  status: string;
  duration_seconds: number;
  stack_trace: string;
  stdout: string;
  stderr: string;
  error_message: string;
  test_case?: TestCaseSummary;
}

export interface TestCaseSummary {
  id: string;
  name: string;
  category: string;
  target_functionality: string;
  target_file: string;
  preconditions: string;
  expected_outcome: string;
}

export interface TestExecution {
  id: string;
  repository_id: string;
  run_type: string;
  status: string;
  duration_seconds: number;
  total_tests: number;
  passed_tests: number;
  failed_tests: number;
  skipped_tests: number;
  errored_tests: number;
  line_coverage_pct: number;
  branch_coverage_pct: number;
  raw_logs: string;
  coverage_details: Record<string, any>;
  exit_code: number;
  created_at: string;
  results: TestResult[];
}

export interface PipelineResult {
  repository_id: string;
  status: string;
  error?: string;
  stages_completed: string[];
  initial_execution_id?: string;
  repair_proposal_id?: string;
  repair_blocked_reason?: string;
  verification_status?: string;
  test_summary?: {
    total: number;
    passed: number;
    failed: number;
    skipped: number;
    errored: number;
  };
}

export interface FailureDiagnosis {
  id: string;
  execution_id: string;
  test_result_id?: string;
  classification: string;
  root_cause: string;
  confidence_score: number;
  supporting_evidence: Record<string, any>;
  recommended_action: string;
  suggested_repair_target: string;
  created_at: string;
}

export interface RepairProposal {
  id: string;
  diagnosis_id: string;
  repair_category: string;
  target_file: string;
  original_code: string;
  proposed_code: string;
  unified_diff: string;
  rationale: string;
  status: string;
  safety_checks_passed: boolean;
  iteration: number;
  created_at: string;
}

export interface VerificationRun {
  id: string;
  repair_proposal_id: string;
  execution_id?: string;
  status: string;
  pre_repair_status: string;
  post_repair_status: string;
  regression_detected: boolean;
  regression_summary: string;
  verification_evidence: Record<string, any>;
  final_recommendation: string;
  created_at: string;
}

export interface MetricResult {
  metric_name: string;
  value: number;
  unit: string;
}

export interface ExperimentResult {
  id: string;
  repository_id: string;
  name: string;
  configuration: string;
  status: string;
  metrics: MetricResult[];
  raw_results: Record<string, any>;
}

export interface SettingsData {
  llm_provider: string;
  openai_api_key?: string;
  openai_model: string;
  has_openai_key: boolean;
  anthropic_api_key?: string;
  anthropic_model: string;
  has_anthropic_key: boolean;
  ollama_base_url: string;
  ollama_model: string;
  custom_api_base: string;
  custom_api_key?: string;
  custom_model: string;
  has_custom_key: boolean;
  test_timeout_seconds: number;
  max_repair_iterations: number;
  isolation_mode: string;
}
