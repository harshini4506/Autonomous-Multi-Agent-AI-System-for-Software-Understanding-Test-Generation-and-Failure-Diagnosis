import React, { useState, useEffect } from "react";
import { Repository, TestExecution, FailureDiagnosis } from "../types/api";
import { api } from "../services/api";
import { StatusBadge } from "../components/StatusBadge";
import {
  Stethoscope, ArrowRight, RefreshCw
} from "lucide-react";

interface DiagnosisPageProps {
  repository: Repository | null;
  onNavigateToRepair?: () => void;
}

export const DiagnosisPage: React.FC<DiagnosisPageProps> = ({ repository, onNavigateToRepair }) => {
  const [diagnoses, setDiagnoses] = useState<FailureDiagnosis[]>([]);
  const [selectedDiag, setSelectedDiag] = useState<FailureDiagnosis | null>(null);
  const [executions, setExecutions] = useState<TestExecution[]>([]);
  const [selectedExecutionId, setSelectedExecutionId] = useState("");
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<{ repositoryId: string; message: string } | null>(null);

  const relevantExecutions = executions.filter(
    (execution) =>
      !["verification", "flaky_rerun", "generation_gate"].includes(execution.run_type),
  );
  const failedExecutions = relevantExecutions.filter(
    (execution) => execution.failed_tests > 0 || execution.errored_tests > 0,
  );
  const selectedExecution =
    executions.find((execution) => execution.id === selectedExecutionId) ?? null;
  const failedResults = (selectedExecution?.results ?? []).filter(
    (result) => result.status === "FAILED" || result.status === "ERROR",
  );
  const executionOptions = failedExecutions.length > 0 ? failedExecutions : relevantExecutions;
  const selectedDiagnosisResult = selectedExecution?.results.find(
    (result) => result.id === selectedDiag?.test_result_id,
  );

  const repositoryId = repository?.id;
  useEffect(() => {
    if (!repositoryId) return;
    let cancelled = false;
    const loadData = async () => {
      try {
        const execs = await api.getExecutions(repositoryId);
        if (cancelled) return;
        setExecutions(execs);
        const relevant = execs.filter(
          (execution) =>
            !["verification", "flaky_rerun", "generation_gate"].includes(execution.run_type),
        );
        const targetExecution =
          relevant.find(
            (execution) => execution.failed_tests > 0 || execution.errored_tests > 0,
          ) ?? relevant[0] ?? null;
        setSelectedExecutionId(targetExecution?.id ?? "");
        if (targetExecution) {
          const diagList = await api.getDiagnoses(targetExecution.id);
          if (cancelled) return;
          setDiagnoses(diagList);
          setSelectedDiag(diagList[0] ?? null);
        } else {
          setDiagnoses([]);
          setSelectedDiag(null);
        }
      } catch (err: unknown) {
        if (cancelled) return;
        setDiagnoses([]);
        setSelectedDiag(null);
        setLoadError({
          repositoryId,
          message: err instanceof Error ? err.message : "Unable to load execution failures.",
        });
      }
    };
    void loadData();
    return () => {
      cancelled = true;
    };
  }, [repositoryId]);

  const handleExecutionChange = async (executionId: string) => {
    if (!repositoryId) return;
    setSelectedExecutionId(executionId);
    setSelectedDiag(null);
    setLoadError(null);
    try {
      const diagList = await api.getDiagnoses(executionId);
      setDiagnoses(diagList);
      setSelectedDiag(diagList[0] ?? null);
    } catch (err: unknown) {
      setDiagnoses([]);
      setLoadError({
        repositoryId,
        message: err instanceof Error ? err.message : "Unable to load failure diagnoses.",
      });
    }
  };

  const handleRunDiagnosis = async () => {
    if (!selectedExecution || failedResults.length === 0) return;
    setLoading(true);
    try {
      const results = await api.diagnoseExecution(selectedExecution.id);
      setDiagnoses(results);
      setSelectedDiag(results[0] ?? null);
    } catch (err: any) {
      alert(`Diagnosis failed: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  if (!repository) {
    return (
      <div className="p-8 text-center text-slate-500 rounded-xl border border-border bg-surface">
        Please select a repository to view failure diagnostics.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-border">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className="text-xs font-mono uppercase tracking-wider text-primary-400">Agent 5: Failure Diagnosis</span>
            <span className="text-slate-500">•</span>
            <span className="text-xs text-slate-400">6-Class Root-Cause Taxonomy</span>
          </div>
          <h2 className="text-xl font-bold text-white tracking-tight">AI Failure Diagnostics</h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Pinpoints defect root causes using execution stack traces, retrieved code symbols, and calibrated Bayesian confidence.
          </p>
        </div>

        <div className="flex items-center gap-3">
          {executionOptions.length > 0 && (
            <select
              aria-label="Execution run to diagnose"
              value={selectedExecution?.id ?? ""}
              onChange={(event) => void handleExecutionChange(event.target.value)}
              className="max-w-64 rounded-lg border border-border bg-surface px-3 py-2 text-xs text-slate-200"
            >
              {executionOptions.map((execution) => (
                <option key={execution.id} value={execution.id}>
                  {new Date(execution.created_at).toLocaleString()} —{" "}
                  {execution.failed_tests + execution.errored_tests} failures
                </option>
              ))}
            </select>
          )}
          <button
            onClick={handleRunDiagnosis}
            disabled={loading || !selectedExecution || failedResults.length === 0}
            className="flex items-center gap-2 px-3.5 py-2 rounded-lg bg-primary-500 hover:bg-primary-400 text-slate-950 font-semibold text-xs shadow-md shadow-cyan-950 transition-all disabled:opacity-50"
          >
            {loading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Stethoscope className="w-3.5 h-3.5" />}
            <span>Diagnose Failed Tests</span>
          </button>
        </div>
      </div>

      {loadError && loadError.repositoryId === repositoryId && (
        <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-950/30 p-3 text-xs text-rose-300">
          Could not load failure diagnostics: {loadError.message}
        </div>
      )}

      {selectedExecution && failedResults.length > 0 && (
        <section className="rounded-xl border border-rose-500/30 bg-rose-950/10 p-4">
          <div className="mb-3 flex items-center justify-between gap-3 border-b border-rose-500/20 pb-3">
            <div>
              <h3 className="text-sm font-bold text-rose-200">
                Failed Test Cases ({failedResults.length})
              </h3>
              <p className="mt-1 text-[11px] text-slate-400">
                This run has {selectedExecution.failed_tests} failed and {selectedExecution.errored_tests} errored tests.
                Each failure is shown with its test description and execution evidence.
              </p>
            </div>
            {!diagnoses.length && (
              <span className="text-[10px] font-mono uppercase text-amber-300">Diagnosis pending</span>
            )}
          </div>
          <div className="space-y-3">
            {failedResults.map((result) => (
              <article key={result.id} className="rounded-lg border border-border bg-[#05080f] p-3">
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge status={result.status} size="sm" />
                  {result.test_case?.category && (
                    <span className="rounded bg-cyan-950 px-2 py-0.5 text-[10px] font-mono uppercase text-cyan-300">
                      {result.test_case.category}
                    </span>
                  )}
                  <h4 className="text-xs font-semibold text-slate-100">{result.test_name}</h4>
                </div>
                <p className="mt-2 text-xs text-slate-300">
                  {result.test_case?.target_functionality || `Repository test: ${result.test_name}`}
                </p>
                {result.test_case?.expected_outcome && (
                  <p className="mt-1 text-[11px] text-slate-400">
                    Expected: {result.test_case.expected_outcome}
                  </p>
                )}
                {result.test_case?.preconditions && (
                  <p className="mt-1 text-[11px] text-slate-400">
                    Preconditions: {result.test_case.preconditions}
                  </p>
                )}
                {result.error_message && (
                  <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap rounded border border-rose-500/20 bg-rose-950/20 p-2 text-[11px] text-rose-200">
                    {result.error_message}
                  </pre>
                )}
                {result.stack_trace && result.stack_trace !== result.error_message && (
                  <details className="mt-2">
                    <summary className="cursor-pointer text-[11px] text-slate-400">
                      Full failure traceback
                    </summary>
                    <pre className="mt-1 max-h-48 overflow-auto whitespace-pre-wrap rounded border border-border bg-surface p-2 text-[10px] text-slate-300">
                      {result.stack_trace}
                    </pre>
                  </details>
                )}
              </article>
            ))}
          </div>
        </section>
      )}

      {diagnoses.length > 0 ? (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Diagnoses List */}
          <div className="rounded-xl border border-border bg-surface p-4 flex flex-col h-[550px]">
            <div className="flex items-center justify-between pb-3 border-b border-border text-xs font-semibold text-slate-300">
              <span>Failure Reports ({diagnoses.length})</span>
              <span className="text-[10px] text-slate-500 font-mono">Calibrated Confidence</span>
            </div>

            <div className="mt-3 overflow-y-auto space-y-2 flex-1 pr-1">
              {diagnoses.map((diag) => {
                const isSelected = selectedDiag?.id === diag.id;
                const failedTest = selectedExecution?.results.find(
                  (result) => result.id === diag.test_result_id,
                );
                return (
                  <div
                    key={diag.id}
                    onClick={() => setSelectedDiag(diag)}
                    className={`p-3.5 rounded-lg border transition-all cursor-pointer ${
                      isSelected
                        ? "bg-surface-raised border-primary-500/50 shadow-sm"
                        : "bg-[#05080f] hover:bg-surface-raised border-border"
                    }`}
                  >
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-[10px] uppercase font-mono px-2 py-0.5 rounded bg-rose-950 text-rose-300 border border-rose-500/30 font-semibold">
                        {diag.classification.replace(/_/g, " ")}
                      </span>
                      <span className="text-xs font-mono font-bold text-cyan-400">
                        {Math.round(diag.confidence_score * 100)}% Conf
                      </span>
                    </div>

                    <h4 className="text-xs font-semibold text-slate-200 line-clamp-2">{diag.root_cause}</h4>
                    {failedTest && (
                      <p className="mt-1 text-[10px] text-rose-300">
                        {failedTest.test_case?.category ?? failedTest.status}: {failedTest.test_name}
                      </p>
                    )}

                    <div className="mt-2.5 pt-2 border-t border-border flex items-center justify-between text-[11px] text-slate-500">
                      <span>Target: {diag.suggested_repair_target}</span>
                      <span className="text-primary-400">Inspect Evidence &rarr;</span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Detailed Diagnosis View */}
          <div className="lg:col-span-2 space-y-4">
            {selectedDiag && (
              <>
                <div className="rounded-xl border border-border bg-surface p-5 space-y-4">
                  <div className="flex items-center justify-between pb-3 border-b border-border">
                    <div>
                      <span className="text-[10px] font-mono uppercase text-slate-500 block">Classified Root Cause</span>
                      <h3 className="text-sm font-bold text-white tracking-tight mt-0.5">
                        {selectedDiag.classification.replace(/_/g, " ").toUpperCase()}
                      </h3>
                    </div>

                    <div className="flex items-center gap-3">
                      <div className="text-right">
                        <span className="text-[10px] font-mono text-slate-500 block uppercase">Calibrated Confidence</span>
                        <span className="text-lg font-bold font-mono text-primary-400">
                          {Math.round(selectedDiag.confidence_score * 100)}%
                        </span>
                      </div>
                    </div>
                  </div>

                  <div>
                    <h4 className="text-xs font-semibold text-slate-300 uppercase tracking-wider font-mono mb-1.5">
                      Root Cause Analysis
                    </h4>
                    <p className="text-xs text-slate-200 leading-relaxed bg-[#05080f] p-3 rounded-lg border border-border">
                      {selectedDiag.root_cause}
                    </p>
                  </div>

                  {selectedDiagnosisResult && (
                    <div className="rounded-lg border border-rose-500/25 bg-rose-950/15 p-3">
                      <h4 className="text-xs font-semibold uppercase tracking-wider text-rose-200">
                        Failing test: {selectedDiagnosisResult.test_name}
                      </h4>
                      <p className="mt-2 text-xs text-slate-200">
                        {selectedDiagnosisResult.test_case?.target_functionality ||
                          `Repository test: ${selectedDiagnosisResult.test_name}`}
                      </p>
                      {selectedDiagnosisResult.test_case?.expected_outcome && (
                        <p className="mt-1 text-[11px] text-slate-400">
                          Expected: {selectedDiagnosisResult.test_case.expected_outcome}
                        </p>
                      )}
                      {selectedDiagnosisResult.error_message && (
                        <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap text-[11px] text-rose-200">
                          {selectedDiagnosisResult.error_message}
                        </pre>
                      )}
                    </div>
                  )}

                  <div>
                    <h4 className="text-xs font-semibold text-slate-300 uppercase tracking-wider font-mono mb-1.5">
                      Recommended Action
                    </h4>
                    <div className="p-3 rounded-lg bg-surface-raised border border-border text-xs text-slate-300 flex items-start gap-2.5">
                      <ArrowRight className="w-4 h-4 text-primary-400 shrink-0 mt-0.5" />
                      <div>
                        <span className="font-semibold text-white">{selectedDiag.recommended_action}</span>
                        <p className="text-[11px] text-slate-400 mt-0.5">
                          Repair target classified as: <span className="font-mono text-cyan-300">{selectedDiag.suggested_repair_target}</span>
                        </p>
                      </div>
                    </div>
                  </div>

                  {selectedDiag.supporting_evidence && (
                    <div>
                      <h4 className="text-xs font-semibold text-slate-300 uppercase tracking-wider font-mono mb-1.5">
                        Supporting Evidence
                      </h4>
                      <pre className="text-[11px] font-mono text-slate-300 bg-[#05080f] p-3 rounded-lg border border-border overflow-x-auto leading-relaxed max-h-48 whitespace-pre-wrap">
                        {JSON.stringify(selectedDiag.supporting_evidence, null, 2)}
                      </pre>
                    </div>
                  )}
                  {onNavigateToRepair && (
                    <button
                      onClick={onNavigateToRepair}
                      className="rounded-lg bg-primary-500 px-3 py-2 text-xs font-semibold text-slate-950 hover:bg-primary-400"
                    >
                      Continue to Self-Healing
                    </button>
                  )}
                </div>
              </>
            )}
          </div>
        </div>
      ) : failedResults.length > 0 ? (
        <div className="rounded-xl border border-amber-500/30 bg-amber-950/15 p-6 text-center">
          <Stethoscope className="mx-auto mb-3 h-8 w-8 text-amber-300" />
          <h3 className="text-sm font-semibold text-amber-100">Failures loaded — diagnosis pending</h3>
          <p className="mx-auto mt-1 max-w-lg text-xs text-slate-300">
            The failed tests and their descriptions are listed above. Run diagnosis to classify each failure
            before proposing a repair.
          </p>
        </div>
      ) : (
        <div className="rounded-xl border border-dashed border-border p-12 text-center bg-surface/50">
          <Stethoscope className="w-10 h-10 text-slate-600 mx-auto mb-3" />
          <h3 className="text-sm font-semibold text-slate-300">
            {selectedExecution ? "No failures in this execution" : "No execution history"}
          </h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto mt-1 mb-4">
            {selectedExecution
              ? "All tests in the selected run passed or were skipped. No diagnosis or repair is appropriate until a real failure is reproduced."
              : "Run the test suite to load positive, negative, and boundary test results here."}
          </p>
        </div>
      )}
    </div>
  );
};
