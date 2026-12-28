import React, { useState, useEffect } from "react";
import {
  Repository, RepairProposal, VerificationRun, FailureDiagnosis, TestResult
} from "../types/api";
import { api } from "../services/api";
import { DiffViewer } from "../components/DiffViewer";
import { StatusBadge } from "../components/StatusBadge";
import {
  ShieldCheck, CheckCircle2, XCircle, AlertTriangle,
  RefreshCw, Sparkles, Check, X, Download
} from "lucide-react";

interface RepairPageProps {
  repository: Repository | null;
  proposalId?: string | null;
}

const NON_REPAIRABLE_DIAGNOSES = new Set([
  "environment_failure",
  "flaky_behavior",
  "insufficient_evidence",
]);

export const RepairPage: React.FC<RepairPageProps> = ({ repository, proposalId }) => {
  const [proposal, setProposal] = useState<RepairProposal | null>(null);
  const [verification, setVerification] = useState<VerificationRun | null>(null);
  const [loading, setLoading] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [diagnoses, setDiagnoses] = useState<FailureDiagnosis[]>([]);
  const [failedTestResults, setFailedTestResults] = useState<TestResult[]>([]);
  const [loadError, setLoadError] = useState("");

  useEffect(() => {
    if (repository) {
      void loadData();
    }
  }, [repository?.id, proposalId]);

  const loadData = async () => {
    if (!repository) return;
    setProposal(null);
    setVerification(null);
    setLoadError("");
    if (proposalId) {
      try {
        const loadedProposal = await api.getRepair(proposalId);
        setProposal(loadedProposal);
        if (loadedProposal.status === "APPLIED") {
          try {
            setVerification(await api.getVerification(proposalId));
          } catch (err: unknown) {
            if (
              !(err instanceof Error) ||
              !err.message.includes("Verification run not found")
            ) {
              setLoadError(
                err instanceof Error ? err.message : "Unable to load verification results.",
              );
            }
          }
        }
      } catch (err: unknown) {
        setLoadError(
          err instanceof Error ? err.message : "Unable to load the repair proposal.",
        );
      }
    }
    try {
      const execs = await api.getExecutions(repository.id);
      const failedExecution = execs.find(
        (execution) =>
          !["verification", "flaky_rerun", "generation_gate"].includes(execution.run_type) &&
          (execution.failed_tests > 0 || execution.errored_tests > 0),
      );
      if (failedExecution) {
        setFailedTestResults(
          failedExecution.results.filter(
            (result) => result.status === "FAILED" || result.status === "ERROR",
          ),
        );
        const diagList = await api.getDiagnoses(failedExecution.id);
        setDiagnoses(diagList);
      } else {
        setFailedTestResults([]);
        setDiagnoses([]);
      }
    } catch (err: unknown) {
      setFailedTestResults([]);
      setDiagnoses([]);
      setLoadError(
        err instanceof Error ? err.message : "Unable to load failure diagnoses.",
      );
    }
  };

  const handleProposeRepair = async () => {
    const diagnosis = diagnoses.find(
      (item) => !NON_REPAIRABLE_DIAGNOSES.has(item.classification),
    );
    if (!diagnosis) return;
    setLoading(true);
    try {
      const p = await api.proposeRepair(diagnosis.id);
      setProposal(p);
    } catch (err: any) {
      alert(`Repair proposal error: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const handleApproveRepair = async (approved: boolean) => {
    if (!proposal) return;
    if (approved && !proposal.safety_checks_passed) {
      alert("This repair proposal did not pass patch validation and cannot be applied.");
      return;
    }
    setLoading(true);
    try {
      const updated = await api.approveRepair(proposal.id, approved, true);
      if (approved) {
        setProposal(updated);
        // Automatically trigger independent verification
        const vRun = await api.verifyRepair(proposal.id);
        setVerification(vRun);
      } else {
        setProposal(null);
        setVerification(null);
      }
    } catch (err: any) {
      alert(`Approval error: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const handleRunVerification = async () => {
    if (!proposal || proposal.status !== "APPLIED") return;
    setLoading(true);
    try {
      const vRun = await api.verifyRepair(proposal.id);
      setVerification(vRun);
    } catch (err: any) {
      alert(`Verification failed: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const handleDownloadCorrectedFiles = async () => {
    if (!proposal) return;
    setDownloading(true);
    try {
      const archive = await api.downloadVerifiedRepair(proposal.id);
      const url = URL.createObjectURL(archive);
      const link = document.createElement("a");
      link.href = url;
      link.download = "autonoma-corrected-files.zip";
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err: unknown) {
      alert(
        `Download failed: ${
          err instanceof Error ? err.message : "Unable to download corrected files."
        }`,
      );
    } finally {
      setDownloading(false);
    }
  };

  if (!repository) {
    return (
      <div className="p-8 text-center text-slate-500 rounded-xl border border-border bg-surface">
        Please select a repository to view repair and self-healing controls.
      </div>
    );
  }

  const canProposeRepair = diagnoses.some(
    (diagnosis) => !NON_REPAIRABLE_DIAGNOSES.has(diagnosis.classification),
  );
  const proposalDiagnosis = diagnoses.find(
    (diagnosis) => diagnosis.id === proposal?.diagnosis_id,
  );
  const repairFailures = proposalDiagnosis?.test_result_id
    ? failedTestResults.filter((result) => result.id === proposalDiagnosis.test_result_id)
    : failedTestResults;

  return (
    <div className="space-y-6">
      {loadError && (
        <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-950/30 p-3 text-xs text-rose-300">
          Could not load repair workflow data: {loadError}
        </div>
      )}
      {/* Top Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-border">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className="text-xs font-mono uppercase tracking-wider text-accent-400">Agents 6 & 7: Self-Healing & Verification</span>
            <span className="text-slate-500">•</span>
            <span className="text-xs text-slate-400">Isolated Workspace Patching</span>
          </div>
          <h2 className="text-xl font-bold text-white tracking-tight">Autonomous Repair & Independent Verification</h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Your approval applies a patch to an isolated workspace. The imported project is updated only if independent verification passes.
          </p>
        </div>

        <div className="flex items-center gap-3">
          {!proposal && canProposeRepair && (
            <button
              onClick={handleProposeRepair}
              disabled={loading}
              className="flex items-center gap-2 px-3.5 py-2 rounded-lg bg-primary-500 hover:bg-primary-400 text-slate-950 font-semibold text-xs shadow-md shadow-cyan-950 transition-all disabled:opacity-50"
            >
              {loading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
              <span>Propose Self-Healing Patch</span>
            </button>
          )}

          {proposal?.status === "APPLIED" && (
            <button
              onClick={handleRunVerification}
              disabled={loading}
              className="flex items-center gap-2 px-3.5 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-semibold text-xs shadow-md shadow-emerald-950 transition-all disabled:opacity-50"
            >
              {loading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <ShieldCheck className="w-3.5 h-3.5" />}
              <span>Verify Repair Execution</span>
            </button>
          )}
        </div>
      </div>

      {!proposal && diagnoses.length > 0 && !canProposeRepair && (
        <div
          role="alert"
          className="rounded-lg border border-amber-500/40 bg-amber-950/30 p-4 text-sm text-amber-200"
        >
          These failures are classified as environmental, flaky, or unsupported by
          sufficient evidence. Resolve the test environment or gather better
          evidence before proposing a code repair.
        </div>
      )}

      {repairFailures.length > 0 && (
        <section className="rounded-xl border border-rose-500/30 bg-rose-950/10 p-4">
          <h3 className="mb-3 text-sm font-bold text-rose-200">
            {proposal ? "Failure linked to this repair" : "Failing tests"}
          </h3>
          <div className="space-y-3">
            {repairFailures.map((result) => (
              <article key={result.id} className="rounded-lg border border-border bg-[#05080f] p-3">
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge status={result.status} size="sm" />
                  {result.test_case?.category && (
                    <span className="rounded bg-cyan-950 px-2 py-0.5 text-[10px] font-mono uppercase text-cyan-300">
                      {result.test_case.category}
                    </span>
                  )}
                  <span className="text-xs font-semibold text-slate-100">{result.test_name}</span>
                </div>
                <p className="mt-2 text-xs text-slate-300">
                  {result.test_case?.target_functionality || `Repository test: ${result.test_name}`}
                </p>
                {result.test_case?.expected_outcome && (
                  <p className="mt-1 text-[11px] text-slate-400">
                    Expected: {result.test_case.expected_outcome}
                  </p>
                )}
                {result.error_message && (
                  <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap text-[11px] text-rose-200">
                    {result.error_message}
                  </pre>
                )}
              </article>
            ))}
          </div>
        </section>
      )}

      {proposal ? (
        <div className="space-y-6">
          {!proposal.safety_checks_passed && (
            <div
              role="alert"
              className="rounded-lg border border-amber-500/40 bg-amber-950/30 p-4 text-sm text-amber-200"
            >
              This proposal did not pass patch validation and cannot be applied.
              Review the rationale and generate a valid proposal before attempting
              self-healing.
            </div>
          )}

          {/* Patch Overview Banner */}
          <div className="rounded-xl border border-border bg-surface p-5">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-border">
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-xs uppercase font-mono px-2 py-0.5 rounded bg-cyan-950 text-cyan-300 border border-cyan-500/30">
                    {proposal.repair_category}
                  </span>
                  <span className="text-xs font-mono text-slate-300 font-semibold">{proposal.target_file}</span>
                </div>
                <h3 className="text-sm font-bold text-white mt-2">{proposal.rationale}</h3>
              </div>

              <div className="flex items-center gap-2">
                <StatusBadge status={proposal.status} size="md" />
                {proposal.status === "AWAITING_APPROVAL" && (
                  <>
                    <button
                      onClick={() => handleApproveRepair(true)}
                      disabled={loading || !proposal.safety_checks_passed}
                      title={!proposal.safety_checks_passed ? "Proposal did not pass patch validation" : undefined}
                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xs font-semibold shadow-sm disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      <Check className="w-3.5 h-3.5" />
                      <span>Approve & Apply</span>
                    </button>
                    <button
                      onClick={() => handleApproveRepair(false)}
                      disabled={loading}
                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-950 hover:bg-rose-900 border border-rose-500/40 text-rose-300 text-xs font-semibold"
                    >
                      <X className="w-3.5 h-3.5" />
                      <span>Reject</span>
                    </button>
                  </>
                )}
              </div>
            </div>

            {/* Unified Diff Viewer */}
            <div className="mt-4">
              <DiffViewer diffText={proposal.unified_diff} maxHeight="380px" />
            </div>
          </div>

          {/* Verification Results Panel */}
          {verification && (
            <div className="rounded-xl border border-border bg-surface p-5 space-y-4">
              <div className="flex items-center justify-between pb-3 border-b border-border">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="w-5 h-5 text-emerald-400" />
                  <h3 className="text-sm font-bold text-white">Independent Verification Verdict</h3>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={verification.status} size="lg" />
                  {verification.status === "VERIFIED" &&
                    verification.verification_evidence?.source_update?.status === "updated" && (
                      <button
                        type="button"
                        onClick={handleDownloadCorrectedFiles}
                        disabled={downloading}
                        className="flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
                      >
                        {downloading
                          ? <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                          : <Download className="h-3.5 w-3.5" />}
                        Download corrected files
                      </button>
                    )}
                </div>
              </div>

              {/* Pre vs Post Comparison Table */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs font-mono">
                <div className="p-3 rounded-lg bg-[#05080f] border border-border">
                  <span className="text-slate-500 block uppercase mb-1">Pre-Repair Outcome</span>
                  <div className="flex items-center gap-1.5 text-rose-400 font-bold text-sm">
                    <XCircle className="w-4 h-4" /> {verification.pre_repair_status}
                  </div>
                </div>

                <div className="p-3 rounded-lg bg-[#05080f] border border-border">
                  <span className="text-slate-500 block uppercase mb-1">Post-Repair Outcome</span>
                  <div className="flex items-center gap-1.5 text-emerald-400 font-bold text-sm">
                    <CheckCircle2 className="w-4 h-4" /> {verification.post_repair_status}
                  </div>
                </div>

                <div className="p-3 rounded-lg bg-[#05080f] border border-border">
                  <span className="text-slate-500 block uppercase mb-1">Regression Suite Check</span>
                  <div className="flex items-center gap-1.5 text-cyan-400 font-bold text-sm">
                    {verification.regression_detected ? (
                      <span className="text-rose-400 flex items-center gap-1">
                        <AlertTriangle className="w-4 h-4" /> Regressions Found
                      </span>
                    ) : (
                      <span className="text-emerald-400 flex items-center gap-1">
                        <CheckCircle2 className="w-4 h-4" /> Clean (0 Regressions)
                      </span>
                    )}
                  </div>
                </div>
              </div>

              <div className="p-3.5 rounded-lg bg-surface-raised border border-border text-xs text-slate-300">
                <span className="text-slate-400 font-semibold block mb-0.5">Verification Evidence:</span>
                <p className="text-slate-200">{verification.final_recommendation}</p>
                {verification.status !== "VERIFIED" && (
                  <p className="mt-2 text-amber-300">
                    The imported project was left unchanged because verification did not pass.
                  </p>
                )}
                {verification.verification_evidence?.source_update?.status === "updated" && (
                  <div className="mt-2 text-emerald-300">
                    <span className="font-semibold">Updated project files:</span>
                    <ul className="mt-1 list-inside list-disc font-mono text-[11px]">
                      {verification.verification_evidence.source_update.files.map((file: string) => (
                        <li key={file}>{file}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {verification.verification_evidence?.source_update?.status === "not_updated" && (
                  <p className="mt-2 text-amber-300">
                    The patch passed in the isolated workspace, but the imported project
                    was not changed: {verification.verification_evidence.source_update.message}
                  </p>
                )}
                <div className="mt-2 text-[11px] font-mono text-slate-400 flex gap-4">
                  <span>Tests Passed: {verification.verification_evidence?.passed_tests}</span>
                  <span>Duration: {verification.verification_evidence?.duration_seconds}s</span>
                  <span>Line Coverage: {verification.verification_evidence?.line_coverage_pct}%</span>
                </div>
              </div>
            </div>
          )}
        </div>
      ) : (
        <div className="rounded-xl border border-dashed border-border p-12 text-center bg-surface/50">
          <ShieldCheck className="w-10 h-10 text-slate-600 mx-auto mb-3" />
          <h3 className="text-sm font-semibold text-slate-300">No Active Repair Proposals</h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto mt-1 mb-4">
            When failure diagnosis uncovers a potential application defect or miscalibrated test assertion, the Repair Agent synthesizes unified diff patches.
          </p>
          {diagnoses.length > 0 && (
            <button
              onClick={handleProposeRepair}
              disabled={loading}
              className="px-4 py-2 rounded-lg bg-primary-500 hover:bg-primary-400 text-slate-950 text-xs font-semibold shadow-md shadow-cyan-950"
            >
              {loading ? "Synthesizing..." : "Synthesize Self-Healing Patch"}
            </button>
          )}
        </div>
      )}
    </div>
  );
};
