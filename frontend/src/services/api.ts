import {
  Repository, RepositoryFile, RepositoryAnalysis, KnowledgeGraphData,
  KnowledgeChunk, TestPlan, TestCase, TestExecution, FailureDiagnosis,
  RepairProposal, VerificationRun, ExperimentResult, SettingsData, PipelineResult
} from "../types/api";

const API_BASE = "http://127.0.0.1:8000/api";

async function fetchApi(url: string, options: RequestInit = {}): Promise<Response> {
  try {
    return await fetch(url, options);
  } catch (error: unknown) {
    if (error instanceof TypeError) {
      throw new Error(
        `Cannot reach the AUTONOMA backend at ${new URL(API_BASE).origin}. ` +
        "Check that the backend is running and allows requests from this page.",
      );
    }
    throw error;
  }
}

async function request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const url = `${API_BASE}${endpoint}`;
  const response = await fetchApi(url, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
  });

  if (!response.ok) {
    let errorDetail = "API Error";
    try {
      const errJson = await response.json();
      errorDetail = errJson.detail || JSON.stringify(errJson);
    } catch {
      errorDetail = await response.text();
    }
    throw new Error(errorDetail || `HTTP ${response.status}`);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const body = await response.text();
  if (!body.trim()) {
    return undefined as T;
  }

  try {
    return JSON.parse(body) as T;
  } catch {
    throw new Error(`Invalid JSON response from ${url}`);
  }
}

export const api = {
  // Health
  getHealth: () => request<{ status: string; app: string; version: string; llm_provider: string }>("/health"),

  // Repositories
  getRepositories: () => request<Repository[]>("/repositories"),
  getRepository: (id: string) => request<Repository>(`/repositories/${id}`),
  uploadZip: async (file: File, name?: string, description?: string) => {
    const formData = new FormData();
    formData.append("file", file);
    if (name) formData.append("name", name);
    if (description) formData.append("description", description);

    const response = await fetchApi(`${API_BASE}/repositories/upload`, {
      method: "POST",
      body: formData,
    });
    if (!response.ok) throw new Error(await response.text());
    return response.json() as Promise<Repository>;
  },
  importRepositoryPair: async (file: File, gitUrl: string, name?: string, branch = "main") => {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("git_url", gitUrl);
    formData.append("branch", branch);
    if (name) formData.append("name", name);

    const response = await fetchApi(`${API_BASE}/repositories/import-pair`, {
      method: "POST",
      body: formData,
    });
    if (!response.ok) {
      let errorDetail = "API Error";
      try {
        const errorJson = await response.json();
        errorDetail = errorJson.detail || JSON.stringify(errorJson);
      } catch {
        errorDetail = await response.text();
      }
      throw new Error(errorDetail || `HTTP ${response.status}`);
    }
    return response.json() as Promise<Repository>;
  },
  importGit: (name: string, git_url: string, branch = "main") =>
    request<Repository>("/repositories/import-git", {
      method: "POST",
      body: JSON.stringify({ name, git_url, branch }),
    }),
  deleteRepository: (id: string) =>
      request<{ repository_deleted: boolean; storage_deleted: boolean }>(
        `/repositories/${id}`,
        { method: "DELETE" },
      ),

  // Files
  getFiles: (repoId: string) => request<RepositoryFile[]>(`/repositories/${repoId}/files`),
  getFile: (repoId: string, fileId: string) => request<RepositoryFile>(`/repositories/${repoId}/files/${fileId}`),

  // Analysis & Knowledge Graph
  triggerAnalysis: (repoId: string) =>
    request<RepositoryAnalysis>(`/repositories/${repoId}/analyze`, { method: "POST" }),
  getAnalysis: (repoId: string) => request<RepositoryAnalysis>(`/repositories/${repoId}/analysis`),
  getKnowledgeGraph: (repoId: string) => request<KnowledgeGraphData>(`/repositories/${repoId}/graph`),
  getChunks: (repoId: string) => request<KnowledgeChunk[]>(`/repositories/${repoId}/chunks`),
  searchKnowledge: (repoId: string, query: string, top_k = 5) =>
    request<any[]>(`/repositories/${repoId}/search-knowledge`, {
      method: "POST",
      body: JSON.stringify({ query, top_k }),
    }),

  // AI Test Planning
  generateTestPlan: (repoId: string) =>
    request<TestPlan>(`/repositories/${repoId}/plan`, { method: "POST" }),
  getTestPlan: (repoId: string) => request<TestPlan>(`/repositories/${repoId}/plan`),
  approveTestPlan: (repoId: string, approved: boolean) =>
    request<TestPlan>(`/repositories/${repoId}/plan/approve`, {
      method: "POST",
      body: JSON.stringify({ approved }),
    }),

  // Test Generation
  generateTests: (repoId: string) =>
    request<TestCase[]>(`/repositories/${repoId}/generate-tests`, { method: "POST" }),
  getTests: (repoId: string) => request<TestCase[]>(`/repositories/${repoId}/tests`),
  getTestCase: (repoId: string, testId: string) => request<TestCase>(`/repositories/${repoId}/tests/${testId}`),
  approveTestCase: (repoId: string, testId: string, is_approved: boolean) =>
    request<TestCase>(`/repositories/${repoId}/tests/${testId}/approve`, {
      method: "POST",
      body: JSON.stringify({ is_approved }),
    }),

  // Execution Center
  executeTests: (repoId: string, run_type = "initial", selected_test_ids?: string[]) =>
    request<TestExecution>(`/repositories/${repoId}/execute`, {
      method: "POST",
      body: JSON.stringify({ run_type, selected_test_ids }),
    }),
  getExecutions: (repoId: string) => request<TestExecution[]>(`/repositories/${repoId}/executions`),
  getExecution: (repoId: string, execId: string) =>
    request<TestExecution>(`/repositories/${repoId}/executions/${execId}`),

  // Failure Diagnosis
  diagnoseExecution: (execId: string) =>
    request<FailureDiagnosis[]>(`/executions/${execId}/diagnose`, { method: "POST" }),
  getDiagnoses: (execId: string) => request<FailureDiagnosis[]>(`/executions/${execId}/diagnoses`),

  // Repair
  proposeRepair: (diagId: string) =>
    request<RepairProposal>(`/diagnoses/${diagId}/propose-repair`, { method: "POST" }),
  getRepair: (repairId: string) => request<RepairProposal>(`/repairs/${repairId}`),
  approveRepair: (repairId: string, approved: boolean, apply_to_workspace = true) =>
    request<RepairProposal>(`/repairs/${repairId}/approve`, {
      method: "POST",
      body: JSON.stringify({ approved, apply_to_workspace }),
    }),

  // Verification
  verifyRepair: (repairId: string) =>
    request<VerificationRun>(`/repairs/${repairId}/verify`, { method: "POST" }),
  getVerification: (repairId: string) => request<VerificationRun>(`/repairs/${repairId}/verification`),
  downloadVerifiedRepair: async (repairId: string) => {
    const response = await fetchApi(`${API_BASE}/repairs/${repairId}/download`);
    if (!response.ok) {
      let errorDetail = "Unable to download corrected files.";
      try {
        const errorJson = await response.json();
        errorDetail = errorJson.detail || JSON.stringify(errorJson);
      } catch {
        errorDetail = await response.text();
      }
      throw new Error(errorDetail || `HTTP ${response.status}`);
    }
    return response.blob();
  },

  // Benchmark
  runBenchmark: (repoId: string, configurations = ["A", "B", "C", "D", "E"], test_budget = 10) =>
    request<ExperimentResult[]>(`/repositories/${repoId}/benchmark`, {
      method: "POST",
      body: JSON.stringify({ configurations, test_budget, inject_mutations: true }),
    }),
  getBenchmarkResults: (repoId: string) => request<ExperimentResult[]>(`/repositories/${repoId}/benchmark/results`),
  getExportJsonUrl: (repoId: string) => `${API_BASE}/repositories/${repoId}/benchmark/export-json`,
  getExportCsvUrl: (repoId: string) => `${API_BASE}/repositories/${repoId}/benchmark/export-csv`,

  // Full Pipeline
  runFullPipeline: (repoId: string, auto_approve_repairs = false) =>
    request<PipelineResult>(`/repositories/${repoId}/run-full-pipeline`, {
      method: "POST",
      body: JSON.stringify({ auto_approve_repairs }),
    }),
  getPipelineStatus: (repoId: string) => request<any>(`/repositories/${repoId}/status`),

  // Settings
  getSettings: () => request<SettingsData>("/settings"),
  updateSettings: (payload: Partial<SettingsData>) =>
    request<SettingsData>("/settings", { method: "POST", body: JSON.stringify(payload) }),
  testLlmConnection: () => request<any>("/settings/test-connection", { method: "POST" }),
};
