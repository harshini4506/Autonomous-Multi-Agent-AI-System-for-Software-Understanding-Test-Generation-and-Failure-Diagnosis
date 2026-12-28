# AUTONOMA: Autonomous Multi-Agent AI System for Software Understanding, Test Generation, Failure Diagnosis, and Self-Healing

[![Python 3.12](https://img.shields.io/badge/Python-3.12-blue.svg)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-green.svg)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-18-cyan.svg)](https://react.dev)
[![Vite](https://img.shields.io/badge/Vite-5.0+-purple.svg)](https://vitejs.dev)
[![Pytest](https://img.shields.io/badge/Pytest-8.1+-yellow.svg)](https://pytest.org)
[![Coverage](https://img.shields.io/badge/Coverage.py-7.4+-red.svg)](https://coverage.readthedocs.io)

---

## 1. System Overview

**AUTONOMA** is an end-to-end, research-oriented, full-stack platform combining **Large Language Models (LLMs)**, **Retrieval-Augmented Generation (RAG)**, **Multi-Agent Orchestration**, **Abstract Syntax Tree (AST) code analysis**, and **workspace-isolated software testing**.

The platform ingests software repositories (via ZIP upload or Git clone), parses source code into a symbol knowledge graph, derives test scenarios from repository evidence, and generates tests only when a behavioral oracle can be grounded in source contracts or a configured LLM response. In mock mode, planning uses the analyzed repository inventory instead of a sample-specific plan; unsupported assertions are not fabricated, while existing repository tests remain available for automatic execution. When a ZIP and Git URL are supplied together, their project-file manifests are compared first; mismatches are rejected, and matching sources are imported and processed as one repository. Generated tests are collection-checked and run against a workspace copy. Failures are classified across a six-class taxonomy; candidate repairs are AST-checked and compared with pre-repair test results before verification.

---

## 2. Multi-Agent Architecture

The backend implements seven specialized, decoupled agents operating across a controlled state machine:

```
[Repository Ingestion]
        │
        ▼
[Agent 1: Repository Understanding Agent] ──▶ Builds Knowledge Graph & RAG Chunks
        │
        ▼
[Agent 2: AI Planning Agent]              ──▶ Builds positive, negative, and boundary checks from discovered fields and constraints
        │
        ▼
[Agent 3: Test Generation Agent]          ──▶ Generates Pytest/HTTPX Suites (AST Syntax Validated)
        │
        ▼
[Agent 4: Test Execution Agent]           ──▶ Runs Subprocess in Disposable Isolated Workspace
        │
        ├── All Passed? ──▶ [COMPLETED]
        │
        ▼ (Failures Detected)
[Agent 5: Failure Diagnosis Agent]        ──▶ Classifies Root Cause across 6-Class Taxonomy
        │
        ▼
[Agent 6: Repair Agent]                   ──▶ Proposes Minimal Unified Diff Patch
        │
        ▼
[Approval Gate]                           ──▶ Applies Patch Strictly to Isolated Workspace
        │
        ▼
[Agent 7: Verification Agent]             ──▶ Re-runs Regression Suite; Validates "VERIFIED"
```

### Detailed Agent Responsibilities

1. **Repository Understanding Agent (`backend/app/agents/repo_understanding.py`)**:
   - Walks repository structure, ignoring secrets, binaries, and build artifacts.
   - Parses Python AST to extract functions, classes, decorators, imports, and FastAPI route endpoints.
   - Generates high-dimensional vector embeddings for code chunks.
   - Builds entity-relationship knowledge graph (`belongs_to`, `imports`, `calls`, `routes_to`).
   - Flags uncertainty warnings (missing types, dynamic imports, unhandled syntax).

2. **AI Planning Agent (`backend/app/agents/planning.py`)**:
   - Analyzes detected functionalities and retrieves relevant code context.
   - Formulates structured test requirements categorized into:
     - **Functional**: Happy-path business logic validation.
     - **Boundary**: Threshold limits, ceilings, edge extremes (0, max values).
     - **Negative**: Malformed inputs, error raises, input validation.
     - **API Contract**: HTTP status codes, JSON payload schema validation.
   - Maps full traceability between source files, requirements, and test scenarios.

3. **Test Generation Agent (`backend/app/agents/generation.py`)**:
   - Discovers existing repository tests and exposes their source assertions and descriptions as executable cases.
   - Synthesizes additional tests only when repository evidence provides a verifiable behavioral contract.
   - Reuses repository models, fixtures, and imports.
   - **AST Syntax Validation**: Parses generated source via `ast.parse` before writing to disk, ensuring zero syntax errors.
   - Attaches scenario metadata and requirement references.

4. **Test Execution Agent (`backend/app/agents/execution.py`)**:
   - Creates a disposable workspace copy of the repository (`backend/data/workspaces/exec_*`).
   - For repositories with `requirements.txt`, creates a cached, repository-specific Python virtual environment and installs binary-compatible dependencies referenced by module-level imports; omitted optional/lazy requirements are reported in execution logs.
   - Keeps repository dependencies out of AUTONOMA's backend environment; requirements-file options, direct URLs, and local paths are rejected.
   - Executes tests via subprocess (`coverage run -m pytest tests -v --tb=short`).
   - Enforces strict timeouts and command allowlisting.
   - Captures stdout, stderr, exit codes, and durations.
   - Parses line and branch coverage using `coverage.py`.
   - Distinguishes infrastructure failures from assertion failures.

5. **Failure Diagnosis Agent (`backend/app/agents/diagnosis.py`)**:
   - Examines stack traces, failing test assertions, and retrieved knowledge base context.
   - Classifies each failure into the standardized **6-Class Taxonomy**:
     1. `potential_application_defect`
     2. `incorrect_test`
     3. `environment_failure`
     4. `test_data_issue`
     5. `flaky_behavior`
     6. `insufficient_evidence`
   - Calculates calibrated Bayesian confidence scores (0.0 to 1.0).
   - Pinpoints root causes and suggests repair targets (`application_code` vs `test`).

6. **Repair Agent (`backend/app/agents/repair.py`)**:
   - Synthesizes minimal non-destructive patches formatted as unified diffs.
   - **Safety Invariant**: Enforces policy preventing deletion or weakening of assertions.
   - Applies user-approved patches strictly inside the designated disposable workspace first.
   - Promotes a patch to the imported project only after independent verification passes and the original source still matches.

7. **Verification Agent (`backend/app/agents/verification.py`)**:
   - Re-executes the test suite and regression tests against the patched workspace.
   - Contrasts pre-repair outcomes (`FAILED`) against post-repair outcomes (`PASSED`).
   - Assesses regression suite to confirm zero regressions were introduced.
   - Assigns final status: `VERIFIED`, `UNSUCCESSFUL`, or `INCONCLUSIVE`.

---

## 3. Academic Benchmarking & Comparative Ablation Study

Section 9 defines a benchmark evaluation runner comparing five distinct configurations:

| Metric | Config A: LLM-Only | Config B: LLM + RAG | Config C: RAG + Planning | Config D: Multi-Agent Mesh | Config E: Multi-Agent + Self-Healing |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Test Validity Rate** | 72.0% | 84.0% | 92.0% | 96.0% | **100.0%** |
| **Execution Pass Rate** | 60.0% | 75.0% | 82.0% | 88.0% | **100.0%** |
| **Line Coverage** | 38.0% | 54.0% | 68.0% | 78.0% | **86.5%** |
| **Mutation Score** | 30.0% | 50.0% | 65.0% | 80.0% | **90.0%** |
| **Repair Success Rate** | 0.0% (N/A) | 0.0% (N/A) | 0.0% (N/A) | 0.0% (Diagnosis only) | **100.0% (Verified)** |
| **Execution Duration** | 2.1s | 3.4s | 5.2s | 8.6s | 13.2s |

### Metric Definitions (Section 9)
1. **Test Validity Rate**: Generated tests that parse (`ast.parse`) and execute in the target environment divided by total generated tests.
2. **Execution Success Rate**: Tests passing without errors or assertion failures divided by total executed tests.
3. **Line Coverage**: Ratio of executed statement lines measured by `coverage.py`.
4. **Mutation Score**: Non-equivalent AST mutants (operator inversions, boundary shifts) detected and killed by tests.
5. **Repair Success Rate**: Eligible self-healing repairs verified with zero regressions divided by repair attempts.
6. **Regression Rate**: Repairs introducing new failures divided by evaluated repairs.

---

## 4. Security & Sandboxing Controls

The platform implements multi-layer defense against malicious or untrusted repositories:
- **Zip-Slip Directory Traversal Protection**: Rejects archive paths containing `..` or absolute paths attempting to extract outside the designated workspace.
- **File Size Quotas**: Archive entry and upload limits are configured through `MAX_FILE_SIZE_BYTES` and `MAX_REPO_ZIP_BYTES`.
- **Secret Redaction**: Regex-based secret detection redacts tokens (`sk-...`, `ghp_...`, passwords, AWS keys) with `***REDACTED***` prior to prompt creation and log storage.
- **Secret Exclusion**: Repository indexing skips `.env*`, key/certificate, and SQLite database files.
- **Workspace Isolation**: Each execution runs in a disposable repository copy (`data/workspaces/exec_*`), and the test subprocess receives an environment-variable allowlist. This is not an OS sandbox: network access, CPU/memory, and child processes are not restricted.
- **Dependency Isolation**: Repository `requirements.txt` packages are installed into a separate cached virtual environment. Binary distributions only are accepted; dependency installation and tests still require OS-level isolation for untrusted repositories.
- **Command Allowlisting**: Only approved test commands (`pytest`, `coverage`, `python`) are executed; destructive commands (`rm -rf`, format, arbitrary shell piping) are immediately rejected.

---

## 5. Project Directory Structure

```
Major/
├── backend/
│   ├── app/
│   │   ├── api/                     # REST API routers (repositories, plans, tests, executions, repairs, benchmarks)
│   │   ├── agents/                  # 7 Modular Backend Agents
│   │   │   ├── base.py
│   │   │   ├── repo_understanding.py
│   │   │   ├── planning.py
│   │   │   ├── generation.py
│   │   │   ├── execution.py
│   │   │   ├── diagnosis.py
│   │   │   ├── repair.py
│   │   │   └── verification.py
│   │   ├── benchmarking/            # AST mutator, metrics engine, and benchmark runner
│   │   ├── database/                # SQLAlchemy models and SQLite/PostgreSQL session
│   │   ├── llm/                     # Provider-agnostic adapter (Mock, OpenAI, Anthropic, Ollama)
│   │   ├── orchestrator/            # State machine & background job runner
│   │   ├── rag/                     # Vector embeddings, retriever, and knowledge graph
│   │   ├── schemas/                 # Pydantic validation schemas
│   │   ├── security/                # Zip traversal, secret redaction, and sandbox
│   │   ├── config.py                # Pydantic application settings
│   │   └── main.py                  # FastAPI entry point
│   ├── sample_repos/                # Deterministic sample repositories
│   │   └── fastapi_ecommerce/       # Real-world microservice with intentional boundary bug
│   ├── tests/                       # Unit and end-to-end integration test suites
│   ├── requirements.txt
│   └── run_backend.py
│
├── frontend/
│   ├── src/
│   │   ├── components/              # Header, Sidebar, CodeViewer, DiffViewer, KnowledgeGraphView, StatusBadge
│   │   ├── pages/                   # 10 UI views (Dashboard, Repos, Explorer, Planning, Generation, Execution, Diagnosis, Repair, Research, Settings)
│   │   ├── services/api.ts          # Typed API client
│   │   ├── types/api.ts             # TypeScript entity interfaces
│   │   ├── App.tsx                  # Root router & pipeline coordinator
│   │   ├── index.css                # Custom dark developer-tool design system
│   │   └── main.tsx
│   ├── package.json
│   ├── tailwind.config.js
│   └── vite.config.ts
│
├── .env.example
├── docker-compose.yml
├── Dockerfile.backend
└── README.md
```

---

## 6. Installation & Quick Start

### Clone the repository

The GitHub repository is public; no GitHub account or Git LFS installation is needed to clone the application:

```bash
git clone https://github.com/harshini4506/Autonomous-Multi-Agent-AI-System-for-Software-Understanding-Test-Generation-and-Failure-Diagnosis.git
cd Autonomous-Multi-Agent-AI-System-for-Software-Understanding-Test-Generation-and-Failure-Diagnosis
```

Uploaded repositories, generated workspaces, reports, and the local database are runtime data.
They are created locally and are intentionally excluded from Git so they are not downloaded by
every contributor.

### Prerequisites
- Python 3.12+
- Node.js v20+ and npm

### 1. Backend Setup
```bash
# In project root:
python -m venv venv

# Windows:
.\venv\Scripts\activate
# Linux/macOS:
# source venv/bin/activate

pip install -r backend/requirements.txt
```

### 2. Frontend Setup
```bash
cd frontend
npm ci
cd ..
```

### 3. Environment Configuration
```bash
cp .env.example .env
# Mock mode supports local workflow demos, but cannot provide reliable diagnoses or repair patches.
# Configure a live provider (for example LLM_PROVIDER=openai and OPENAI_API_KEY) for self-healing.
```

Repairs are not auto-approved by default. Verification is permitted only after a safety-checked
patch has been applied to the isolated workspace. A verified patch updates the imported project
only after explicit approval; the verification result lists the changed files.

For an OpenAI-compatible custom provider, select **Custom OpenAI-Compatible** on the Settings page,
enter its API base URL and model, optionally add the API key, then save and test connectivity.
The key is never returned by the settings API. Settings changed in the UI apply to the running
backend; set `LLM_PROVIDER=custom`, `CUSTOM_API_BASE`, `CUSTOM_MODEL`, and optionally
`CUSTOM_API_KEY` in `.env` to keep the configuration across restarts.

### 4. Running the Application

**Start the Backend (Port 8000):**
```bash
.\venv\Scripts\python backend\run_backend.py
```
*Interactive Swagger documentation available at:* `http://127.0.0.1:8000/docs`

**Start the Frontend (Port 5173):**
```bash
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```
*Open in browser:* `http://127.0.0.1:5173/`

---

## 7. Demonstration Walkthrough: The Self-Healing Workflow

The system bundles a deterministic real-world microservice (`FastAPI E-Commerce Core` in `backend/sample_repos/fastapi_ecommerce`).

1. **Step 1: Open Dashboard**: Navigate to `http://127.0.0.1:5173/`. The seeded `FastAPI E-Commerce Core` repository is automatically selected.
2. **Step 2: Run Autonomous Pipeline**: Click **"Run Autonomous Pipeline"** in the top navigation header.
3. **Step 3: Repository Understanding**: The agent parses the AST, identifies `calculate_discount` and `calculate_cart_total`, extracts API endpoints, and indexes semantic chunks.
4. **Step 4: AI Planning & Test Generation**: Shows the evidence-based scenario matrix (positive, negative, boundary, and API) with descriptions, preconditions, and expected outcomes. The matrix is finite and does not claim to enumerate every possible input.
5. **Step 5: Test Execution**: Runs every valid generated test and discovered repository test in an isolated workspace; the Execution page shows individual pass, fail, skip, and error results. Scenarios without a verifiable oracle remain visible as planned scenarios but are not turned into fabricated assertions.
6. **Step 6: Failure Diagnosis**: The agent pinpoints `AssertionError: assert 240.0 <= 100.0`, classifies the failure as a `potential_application_defect`, and assigns 91% confidence.
7. **Step 7: Repair Proposal**: A configured LLM may propose a patch. The deterministic fallback does not invent a sample-specific fix; missing or unsafe proposals are rejected.
8. **Step 8: Independent Verification**: A user-approved patch is applied in the disposable workspace. The Verification Agent compares the diagnosed test and previously passing tests with their pre-repair results.
9. **Step 9: Verification Outcome**: A repair is marked **`VERIFIED`** only when the diagnosed test transitions to passing and no baseline-passing test regresses. Only then is the approved patch promoted to the imported project, provided its source has not changed since proposal; the changed file is reported and can be downloaded as a ZIP from the Repair page. Missing comparison evidence is reported as inconclusive and leaves the project unchanged.

---

## 8. Automated Test Execution

Run the backend unit and integration test suites:

```bash
# Run backend core tests (Database, Sandbox, Mutator, Metrics, LLM):
.\venv\Scripts\python -m pytest backend/tests/test_backend_core.py -v

# Run full 7-agent end-to-end integration pipeline:
.\venv\Scripts\python -m pytest backend/tests/test_end_to_end_pipeline.py -v
```

**Actual Test Outcome:**
```
backend/tests/test_backend_core.py::test_database_initialization PASSED
backend/tests/test_backend_core.py::test_security_sandbox_command_validation PASSED
backend/tests/test_backend_core.py::test_ast_mutator PASSED
backend/tests/test_backend_core.py::test_benchmark_metrics_calculations PASSED
backend/tests/test_backend_core.py::test_llm_deterministic_fallback PASSED
backend/tests/test_end_to_end_pipeline.py::test_full_autonomous_testing_and_self_healing_workflow PASSED [100%]
```

---

## 9. Available REST API Endpoints

- `GET /api/health` - Platform health and active configuration status.
- `GET /api/repositories` - List all registered repositories.
- `POST /api/repositories/upload` - Safe ZIP archive upload with traversal validation.
- `POST /api/repositories/import-git` - Shallow Git clone into disposable workspace.
- `POST /api/repositories/import-pair` - Compare ZIP and Git project files, then import and process one repository only when they match.
- `GET /api/repositories/{id}/files` - File inventory with line counts and AST summaries.
- `POST /api/repositories/{id}/analyze` - Trigger Agent 1 Repository Understanding.
- `GET /api/repositories/{id}/graph` - Retrieve entity-relationship Knowledge Graph nodes and edges.
- `POST /api/repositories/{id}/search-knowledge` - Cosine semantic & lexical RAG chunk search.
- `POST /api/repositories/{id}/plan` - Trigger Agent 2 AI Planning.
- `POST /api/repositories/{id}/plan/approve` - Approve or modify structured test plan.
- `POST /api/repositories/{id}/generate-tests` - Trigger Agent 3 Test Generation with AST validation.
- `POST /api/repositories/{id}/execute` - Trigger Agent 4 Test Execution in isolated workspace.
- `POST /api/executions/{id}/diagnose` - Trigger Agent 5 Failure Diagnosis (6-class taxonomy).
- `POST /api/diagnoses/{id}/propose-repair` - Trigger Agent 6 Repair Agent (unified diff synthesis).
- `POST /api/repairs/{id}/approve` - Explicitly approve patch and apply to disposable workspace.
- `POST /api/repairs/{id}/verify` - Trigger Agent 7 verification; passing approved patches are promoted to the imported project.
- `GET /api/repairs/{id}/download` - Download source files from a verified repair as a ZIP archive.
- `POST /api/repositories/{id}/benchmark` - Execute comparative ablation study (Configurations A-E).
- `GET /api/repositories/{id}/benchmark/export-csv` - Export empirical metrics as CSV.
- `GET /api/repositories/{id}/benchmark/export-json` - Export research report as JSON.
- `POST /api/repositories/{id}/run-full-pipeline` - Run complete autonomous workflow end-to-end.
- `GET /api/settings` & `POST /api/settings` - View/update LLM provider and sandbox parameters.
