import React, { useState, useEffect } from "react";
import { Repository, TestExecution, FailureDiagnosis } from "../types/api";
import { api } from "../services/api";
import { StatusBadge } from "../components/StatusBadge";
import {
  Stethoscope, AlertOctagon, CheckCircle2, ShieldAlert,
  ArrowRight, FileText, Bug, Check, RefreshCw
} from "lucide-react";

interface DiagnosisPageProps {
  repository: Repository | null;
  onNavigateToRepair?: () => void;
}

export const DiagnosisPage: React.FC<DiagnosisPageProps> = ({ repository, onNavigateToRepair }) => {
  const [diagnoses, setDiagnoses] = useState<FailureDiagnosis[]>([]);
  const [selectedDiag, setSelectedDiag] = useState<FailureDiagnosis | null>(null);
  const [executions, setExecutions] = useState<TestExecution[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (repository) {
      loadData();
    }
  }, [repository]);

  const loadData = async () => {
    if (!repository) return;
    try {
      const execs = await api.getExecutions(repository.id);
      setExecutions(execs);
      if (execs.length > 0) {
        const diagList = await api.getDiagnoses(execs[0].id);
        setDiagnoses(diagList);
        if (diagList.length > 0) setSelectedDiag(diagList[0]);
      }
    } catch {
      setDiagnoses([]);
    }
  };

  const handleRunDiagnosis = async () => {
    if (!executions.length) return;
    setLoading(true);
    try {
      const latest = executions[0];
      const results = await api.diagnoseExecution(latest.id);
      setDiagnoses(results);
      if (results.length > 0) setSelectedDiag(results[0]);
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
          <button
            onClick={handleRunDiagnosis}
            disabled={loading || executions.length === 0}
            className="flex items-center gap-2 px-3.5 py-2 rounded-lg bg-primary-500 hover:bg-primary-400 text-slate-950 font-semibold text-xs shadow-md shadow-cyan-950 transition-all disabled:opacity-50"
          >
            {loading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Stethoscope className="w-3.5 h-3.5" />}
            <span>Run Diagnosis</span>
          </button>
        </div>
      </div>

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
                </div>
              </>
            )}
          </div>
        </div>
      ) : (
        <div className="rounded-xl border border-dashed border-border p-12 text-center bg-surface/50">
          <Stethoscope className="w-10 h-10 text-slate-600 mx-auto mb-3" />
          <h3 className="text-sm font-semibold text-slate-300">No Failures Analyzed</h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto mt-1 mb-4">
            Execute a test run with defects to trigger the failure diagnosis agent.
          </p>
          <button
            onClick={handleRunDiagnosis}
            disabled={loading || executions.length === 0}
            className="px-4 py-2 rounded-lg bg-primary-500 hover:bg-primary-400 text-slate-950 text-xs font-semibold shadow-md shadow-cyan-950"
          >
            {loading ? "Analyzing..." : "Analyze Latest Execution Failures"}
          </button>
        </div>
      )}
    </div>
  );
};
