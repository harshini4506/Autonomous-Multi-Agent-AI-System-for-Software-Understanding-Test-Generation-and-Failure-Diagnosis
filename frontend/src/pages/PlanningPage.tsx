import React, { useState, useEffect } from "react";
import { Repository, TestPlan, Scenario } from "../types/api";
import { api } from "../services/api";
import {
  FileSpreadsheet, CheckCircle2, ShieldAlert, Sparkles,
  Layers, ArrowRight, Check, RefreshCw
} from "lucide-react";

interface PlanningPageProps {
  repository: Repository | null;
  onNavigateToGen?: () => void;
}

export const PlanningPage: React.FC<PlanningPageProps> = ({ repository, onNavigateToGen }) => {
  const [plan, setPlan] = useState<TestPlan | null>(null);
  const [loading, setLoading] = useState(false);
  const [categoryFilter, setCategoryFilter] = useState<string>("all");

  useEffect(() => {
    if (repository) {
      loadPlan();
    }
  }, [repository]);

  const loadPlan = async () => {
    if (!repository) return;
    try {
      const p = await api.getTestPlan(repository.id);
      setPlan(p);
    } catch {
      setPlan(null);
    }
  };

  const handleGeneratePlan = async () => {
    if (!repository) return;
    setLoading(true);
    try {
      const p = await api.generateTestPlan(repository.id);
      setPlan(p);
    } catch (err: any) {
      alert(`Planning failed: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const handleToggleApproval = async () => {
    if (!repository || !plan) return;
    try {
      const updated = await api.approveTestPlan(repository.id, !plan.approved);
      setPlan(updated);
    } catch (err: any) {
      alert(`Approval error: ${err.message}`);
    }
  };

  if (!repository) {
    return (
      <div className="p-8 text-center text-slate-500 rounded-xl border border-border bg-surface">
        Please select a repository to view or generate an AI Test Plan.
      </div>
    );
  }

  const scenarios: Scenario[] = plan?.scenarios || [];
  const filteredScenarios = scenarios.filter((s) =>
    categoryFilter === "all" ? true : s.category === categoryFilter
  );

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-border">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className="text-xs font-mono uppercase tracking-wider text-primary-400">Agent 2: Planning</span>
            <span className="text-slate-500">•</span>
            <span className="text-xs text-slate-400">Structured Requirements Matrix</span>
          </div>
          <h2 className="text-xl font-bold text-white tracking-tight">AI Test Strategy & Planning</h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Derives positive, negative, boundary, and API testing requirements from repository AST evidence.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={handleGeneratePlan}
            disabled={loading}
            className="flex items-center gap-2 px-3.5 py-2 rounded-lg bg-primary-500 hover:bg-primary-400 text-slate-950 font-semibold text-xs shadow-md shadow-cyan-950 transition-all disabled:opacity-50"
          >
            {loading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
            <span>{plan ? "Regenerate Plan" : "Generate AI Test Plan"}</span>
          </button>

          {plan && (
            <button
              onClick={handleToggleApproval}
              className={`flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-semibold border transition-all ${
                plan.approved
                  ? "bg-emerald-950/70 text-emerald-300 border-emerald-500/40"
                  : "bg-surface-raised text-amber-300 border-amber-500/40 hover:bg-slate-800"
              }`}
            >
              <Check className="w-3.5 h-3.5" />
              <span>{plan.approved ? "Plan Approved" : "Approve Plan"}</span>
            </button>
          )}
        </div>
      </div>

      {plan ? (
        <div className="space-y-6">
          {/* Strategy Summary Card */}
          <div className="rounded-xl border border-border bg-surface p-5">
            <div className="flex items-center justify-between mb-2">
              <h3 className="text-sm font-bold text-white tracking-tight">{plan.title}</h3>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-800 text-slate-400">
                Created: {new Date(plan.created_at).toLocaleTimeString()}
              </span>
            </div>
            <p className="text-xs text-slate-300 leading-relaxed">{plan.strategy_summary}</p>
          </div>

          <div className="flex flex-col gap-3 rounded-lg border border-cyan-500/20 bg-cyan-950/20 p-3 text-xs text-slate-300 sm:flex-row sm:items-center sm:justify-between">
            <p>
              Approving saves the plan review state only; it does not generate or run tests.
              Test Generation is a separate step. A scenario without a verifiable
              source-backed expectation is not fabricated into a test; the repository's
              existing tests are still run automatically.
            </p>
            {onNavigateToGen && (
              <button
                type="button"
                onClick={onNavigateToGen}
                className="flex shrink-0 items-center gap-1.5 font-semibold text-cyan-300 hover:text-cyan-200"
              >
                Open Test Generation
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            )}
          </div>

          {/* Filter Pills */}
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="text-xs text-slate-500 font-medium">Filter Category:</span>
              {["all", "functional", "boundary", "negative", "api"].map((cat) => (
                <button
                  key={cat}
                  onClick={() => setCategoryFilter(cat)}
                  className={`px-2.5 py-1 rounded-md text-xs font-mono uppercase transition-all ${
                    categoryFilter === cat
                      ? "bg-primary-500/20 text-primary-300 border border-primary-500/40 font-semibold"
                      : "text-slate-400 hover:text-slate-200 bg-surface border border-border"
                  }`}
                >
                  {cat}
                </button>
              ))}
            </div>

            <span className="text-xs text-slate-400 font-mono">
              Showing {filteredScenarios.length} of {scenarios.length} scenarios
            </span>
          </div>

          {/* Scenarios Cards Grid */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {filteredScenarios.map((scen) => (
              <div key={scen.id} className="p-4 rounded-xl border border-border bg-surface flex flex-col justify-between">
                <div>
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-surface-raised text-primary-400 border border-border font-semibold">
                      {scen.id}
                    </span>
                    <div className="flex items-center gap-2">
                      <span className={`text-[10px] uppercase font-mono px-2 py-0.5 rounded ${
                        scen.priority === "critical" ? "bg-rose-950 text-rose-300 border border-rose-500/30" : "bg-slate-800 text-slate-400"
                      }`}>
                        {scen.priority}
                      </span>
                      <span className="text-[10px] uppercase font-mono px-2 py-0.5 rounded bg-cyan-950 text-cyan-300 border border-cyan-500/30">
                        {scen.category}
                      </span>
                    </div>
                  </div>

                  <h4 className="text-sm font-semibold text-slate-100">{scen.title}</h4>
                  <p className="text-xs text-slate-400 mt-1">{scen.description}</p>

                  <div className="mt-3 space-y-1.5 text-xs font-mono bg-[#05080f] p-2.5 rounded border border-border">
                    <div className="text-slate-400">
                      <span className="text-slate-500">Target File:</span> {scen.target_file}
                    </div>
                    <div className="text-slate-400">
                      <span className="text-slate-500">Functionality:</span> {scen.target_functionality}
                    </div>
                    <div className="text-emerald-400/90">
                      <span className="text-slate-500">Expectation:</span> {scen.expected_outcome}
                    </div>
                    <div className="border-t border-border pt-1.5 text-slate-400">
                      <span className="text-slate-500">Verifiable checks:</span>
                      {scen.checks?.length ? (
                        <ul className="mt-1 space-y-1">
                          {scen.checks.map((check, index) => (
                            <li key={`${scen.id}-check-${index}`}>
                              {check.call || "Call unspecified"} {"->"} {check.expect || "Expectation unspecified"}
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <span className="ml-1 text-amber-300">
                          No verifiable assertion is available; existing repository tests still run automatically.
                        </span>
                      )}
                    </div>
                  </div>
                </div>

                <div className="mt-3 pt-2 border-t border-border/60 text-[11px] text-slate-500 flex justify-between items-center">
                  <span>Preconditions: {scen.preconditions}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div className="rounded-xl border border-dashed border-border p-12 text-center bg-surface/50">
          <FileSpreadsheet className="w-10 h-10 text-slate-600 mx-auto mb-3" />
          <h3 className="text-sm font-semibold text-slate-300">No Test Plan Formulated Yet</h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto mt-1 mb-4">
            The AI Planning Agent will synthesize structured test requirements and priorities from repository source code.
          </p>
          <button
            onClick={handleGeneratePlan}
            disabled={loading}
            className="px-4 py-2 rounded-lg bg-primary-500 hover:bg-primary-400 text-slate-950 text-xs font-semibold shadow-md shadow-cyan-950"
          >
            {loading ? "Formulating Test Plan..." : "Generate Test Plan"}
          </button>
        </div>
      )}
    </div>
  );
};
