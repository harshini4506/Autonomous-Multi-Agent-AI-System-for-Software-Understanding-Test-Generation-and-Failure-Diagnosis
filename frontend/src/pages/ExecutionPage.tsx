import React, { useState, useEffect } from "react";
import { Repository, TestExecution, TestResult } from "../types/api";
import { api } from "../services/api";
import { StatusBadge } from "../components/StatusBadge";
import {
  PlayCircle, AlertTriangle, Terminal, RefreshCw, Stethoscope
} from "lucide-react";

interface ExecutionPageProps {
  repository: Repository | null;
  onNavigateToDiag?: () => void;
}

export const ExecutionPage: React.FC<ExecutionPageProps> = ({ repository, onNavigateToDiag }) => {
  const [executions, setExecutions] = useState<TestExecution[]>([]);
  const [selectedExec, setSelectedExec] = useState<TestExecution | null>(null);
  const [selectedResult, setSelectedResult] = useState<TestResult | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const repositoryId = repository?.id;
    if (!repositoryId) return;
    let cancelled = false;
    const loadExecutions = async () => {
      try {
        const list = await api.getExecutions(repositoryId);
        if (cancelled) return;
        const nextExecution = list[0] ?? null;
        setExecutions(list);
        setSelectedExec(nextExecution);
        setSelectedResult(nextExecution?.results?.[0] ?? null);
      } catch {
        if (cancelled) return;
        setExecutions([]);
        setSelectedExec(null);
        setSelectedResult(null);
      }
    };
    void loadExecutions();
    return () => {
      cancelled = true;
    };
  }, [repository?.id]);

  const handleStartExecution = async () => {
    if (!repository) return;
    setLoading(true);
    try {
      const exec = await api.executeTests(repository.id, "initial");
      setExecutions([exec, ...executions]);
      setSelectedExec(exec);
      if (exec.results?.length > 0) setSelectedResult(exec.results[0]);
    } catch (err: any) {
      alert(`Execution failed: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  if (!repository) {
    return (
      <div className="p-8 text-center text-slate-500 rounded-xl border border-border bg-surface">
        Please select a repository to view test execution runs.
      </div>
    );
  }

  const categoryLabel = (category: string) =>
    category === "functional" ? "positive" :
    category === "api" ? "positive / API" : category;
  const resultsByCategory = (selectedExec?.results ?? []).reduce<
    Record<string, { passed: number; failed: number; errored: number; total: number }>
  >((groups, result) => {
    const category = result.test_case?.category ?? "unclassified";
    const group = groups[category] ?? { passed: 0, failed: 0, errored: 0, total: 0 };
    group.total += 1;
    if (result.status === "PASSED") group.passed += 1;
    if (result.status === "FAILED") group.failed += 1;
    if (result.status === "ERROR") group.errored += 1;
    groups[category] = group;
    return groups;
  }, {});

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-border">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className="text-xs font-mono uppercase tracking-wider text-primary-400">Agent 4: Execution</span>
            <span className="text-slate-500">•</span>
            <span className="text-xs text-slate-400">Isolated Subprocess Workspace</span>
          </div>
          <h2 className="text-xl font-bold text-white tracking-tight">Isolated Test Execution Center</h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Executes test suites in disposable sandboxed workspaces, captures execution traces, and calculates code coverage.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={handleStartExecution}
            disabled={loading}
            className="flex items-center gap-2 px-3.5 py-2 rounded-lg bg-primary-500 hover:bg-primary-400 text-slate-950 font-semibold text-xs shadow-md shadow-cyan-950 transition-all disabled:opacity-50"
          >
            {loading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <PlayCircle className="w-3.5 h-3.5" />}
            <span>{loading ? "Executing Test Suite..." : "Execute Test Suite"}</span>
          </button>
          {selectedExec && selectedExec.failed_tests + selectedExec.errored_tests > 0 && (
            <button
              onClick={onNavigateToDiag}
              className="flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-950/40 px-3.5 py-2 text-xs font-semibold text-rose-200 transition-colors hover:bg-rose-900/50"
            >
              <Stethoscope className="h-3.5 w-3.5" />
              Diagnose failures
            </button>
          )}
        </div>
      </div>

      {selectedExec ? (
        <div className="space-y-6">
          {/* Execution Metrics Bar */}
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
            <div className="p-3.5 rounded-xl border border-border bg-surface">
              <span className="text-[11px] text-slate-500 block uppercase font-mono">Status</span>
              <div className="mt-1">
                <StatusBadge status={selectedExec.status} size="sm" />
              </div>
            </div>

            <div className="p-3.5 rounded-xl border border-border bg-surface">
              <span className="text-[11px] text-slate-500 block uppercase font-mono">Pass / Total</span>
              <div className="mt-1 text-lg font-bold font-mono text-slate-200">
                <span className="text-emerald-400">{selectedExec.passed_tests}</span> / {selectedExec.total_tests}
              </div>
            </div>

            <div className="p-3.5 rounded-xl border border-border bg-surface">
              <span className="text-[11px] text-slate-500 block uppercase font-mono">Failed</span>
              <div className="mt-1 text-lg font-bold font-mono text-rose-400">
                {selectedExec.failed_tests}
              </div>
            </div>

            <div className="p-3.5 rounded-xl border border-border bg-surface">
              <span className="text-[11px] text-slate-500 block uppercase font-mono">Line Coverage</span>
              <div className="mt-1 text-lg font-bold font-mono text-cyan-400">
                {selectedExec.line_coverage_pct}%
              </div>
            </div>

            <div className="p-3.5 rounded-xl border border-border bg-surface">
              <span className="text-[11px] text-slate-500 block uppercase font-mono">Duration</span>
              <div className="mt-1 text-lg font-bold font-mono text-slate-300">
                {selectedExec.duration_seconds}s
              </div>
            </div>
          </div>

          <section className="rounded-xl border border-border bg-surface p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">
                Results by test type
              </h3>
              <p className="text-[11px] text-slate-400">
                Pass / Total includes all executed categories, not just positive tests.
              </p>
            </div>
            <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
              {Object.entries(resultsByCategory).map(([category, counts]) => (
                <div key={category} className="rounded-lg border border-border bg-[#05080f] p-3">
                  <div className="text-[10px] font-mono uppercase text-cyan-300">
                    {categoryLabel(category)}
                  </div>
                  <div className="mt-1 text-xs text-slate-200">
                    {counts.passed} passed / {counts.total} total
                  </div>
                  {(counts.failed > 0 || counts.errored > 0) && (
                    <div className="mt-1 text-[11px] text-rose-300">
                      {counts.failed} failed • {counts.errored} errors
                    </div>
                  )}
                </div>
              ))}
              {Object.keys(resultsByCategory).length === 0 && (
                <p className="text-xs text-slate-500">No categorized test results are available.</p>
              )}
            </div>
          </section>

          {/* Test Outcomes and Console Logs */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Outcomes Drawer */}
            <div className="rounded-xl border border-border bg-surface p-4 flex flex-col h-[550px]">
              <div className="flex items-center justify-between pb-3 border-b border-border text-xs font-semibold text-slate-300">
                <span>Test Outcomes ({selectedExec.results?.length || 0})</span>
                <span className="text-[10px] text-slate-500 font-mono">Exit: {selectedExec.exit_code}</span>
              </div>

              <div className="mt-3 overflow-y-auto space-y-2 flex-1 pr-1">
                {selectedExec.results?.map((res) => {
                  const isSelected = selectedResult?.id === res.id;
                  return (
                    <div
                      key={res.id}
                      onClick={() => setSelectedResult(res)}
                      className={`p-3 rounded-lg border transition-all cursor-pointer ${
                        isSelected
                          ? "bg-surface-raised border-primary-500/50 shadow-sm"
                          : "bg-[#05080f] hover:bg-surface-raised border-border"
                      }`}
                    >
                      <div className="flex items-center justify-between mb-1">
                        <span className="text-xs font-mono font-bold text-slate-200 truncate max-w-[170px]">
                          {res.test_name}
                        </span>
                        <StatusBadge status={res.status} size="sm" />
                      </div>
                      <div className="text-[11px] text-slate-400 flex items-center justify-between mt-1.5 font-mono">
                        <span>Duration: {res.duration_seconds}s</span>
                        {res.error_message && (
                          <span className="text-rose-400 truncate max-w-[120px]">{res.error_message}</span>
                        )}
                      </div>
                      {res.test_case?.category && (
                        <span className="mt-1 inline-block text-[10px] uppercase font-mono text-cyan-300">
                          {categoryLabel(res.test_case.category)}
                        </span>
                      )}
                      <p className="mt-2 text-[11px] text-slate-400 line-clamp-2">
                        {res.test_case?.expected_outcome ||
                          res.test_case?.target_functionality ||
                          `Repository test: ${res.test_name}`}
                      </p>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Terminal Logs & Stack Trace */}
            <div className="lg:col-span-2 space-y-3">
              <div className="rounded-xl border border-border bg-surface p-4">
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center gap-2">
                    <Terminal className="w-4 h-4 text-cyan-400" />
                    <h3 className="text-xs font-bold text-slate-200 uppercase tracking-wider font-mono">
                      Execution Console Logs & Stack Traces
                    </h3>
                  </div>
                  <span className="text-[10px] text-slate-500 font-mono">
                    Run ID: {selectedExec.id.slice(0, 8)}
                  </span>
                </div>

                {selectedResult && selectedResult.stack_trace ? (
                  <div className="mb-3 p-3 rounded-lg bg-rose-950/20 border border-rose-500/30 text-rose-300 text-xs font-mono">
                    <div className="font-semibold text-rose-200 mb-1 flex items-center gap-1.5">
                      <AlertTriangle className="w-3.5 h-3.5 text-rose-400" />
                      Stack Trace for {selectedResult.test_name}:
                    </div>
                    <pre className="overflow-x-auto text-[11px] whitespace-pre-wrap leading-relaxed">
                      {selectedResult.stack_trace}
                    </pre>
                  </div>
                ) : null}

                {selectedResult && (
                  <div className="mb-3 rounded-lg border border-border bg-surface-raised p-3 text-xs">
                    <div className="font-semibold text-slate-200">Test description</div>
                    <p className="mt-1 text-slate-300">
                      {selectedResult.test_case?.target_functionality ||
                        `Repository test: ${selectedResult.test_name}`}
                    </p>
                    {selectedResult.test_case?.expected_outcome && (
                      <p className="mt-1 text-slate-400">
                        Expected: {selectedResult.test_case.expected_outcome}
                      </p>
                    )}
                    {selectedResult.test_case?.preconditions && (
                      <p className="mt-1 text-slate-400">
                        Preconditions: {selectedResult.test_case.preconditions}
                      </p>
                    )}
                    {selectedResult.test_case?.target_file && (
                      <p className="mt-1 font-mono text-[11px] text-slate-500">
                        Source: {selectedResult.test_case.target_file}
                      </p>
                    )}
                  </div>
                )}

                <div className="rounded-lg bg-[#05080f] border border-border p-3 max-h-[420px] overflow-auto font-mono text-xs text-slate-300 whitespace-pre-wrap leading-relaxed">
                  {selectedExec.raw_logs || "No standard output captured."}
                </div>
              </div>
            </div>
          </div>
        </div>
      ) : (
        <div className="rounded-xl border border-dashed border-border p-12 text-center bg-surface/50">
          <PlayCircle className="w-10 h-10 text-slate-600 mx-auto mb-3" />
          <h3 className="text-sm font-semibold text-slate-300">No Execution History Yet</h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto mt-1 mb-4">
            Execute the generated test suites inside an isolated workspace to trace outcomes and coverage.
          </p>
          <button
            onClick={handleStartExecution}
            disabled={loading}
            className="px-4 py-2 rounded-lg bg-primary-500 hover:bg-primary-400 text-slate-950 text-xs font-semibold shadow-md shadow-cyan-950"
          >
            {loading ? "Executing..." : "Start Test Execution"}
          </button>
        </div>
      )}
    </div>
  );
};
