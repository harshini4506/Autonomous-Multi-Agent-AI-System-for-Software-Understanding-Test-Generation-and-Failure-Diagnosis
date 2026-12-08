import React from "react";
import { Repository } from "../types/api";
import { StatusBadge } from "./StatusBadge";
import { Play, Sparkles, CheckCircle, RefreshCw, Cpu, Layers, AlertTriangle, X } from "lucide-react";

interface HeaderProps {
  repositories: Repository[];
  selectedRepo: Repository | null;
  onSelectRepo: (repo: Repository) => void;
  onRunPipeline: () => void;
  isRunningPipeline: boolean;
  serverHealthy: boolean;
  onRefresh: () => void;
}

export const Header: React.FC<HeaderProps> = ({
  repositories,
  selectedRepo,
  onSelectRepo,
  onRunPipeline,
  isRunningPipeline,
  serverHealthy,
  onRefresh,
}) => {
  const [pendingRepo, setPendingRepo] = React.useState<Repository | null>(null);

  const selectRepository = (repo: Repository) => {
    if (repo.status !== "COMPLETED") {
      setPendingRepo(repo);
      return;
    }
    onSelectRepo(repo);
  };

  const proceedWithPendingRepository = () => {
    if (pendingRepo) {
      onSelectRepo(pendingRepo);
      setPendingRepo(null);
    }
  };

  return (
    <>
    <header className="h-16 border-b border-border bg-surface/90 backdrop-blur-md sticky top-0 z-30 px-6 flex items-center justify-between">
      {/* Brand & Title */}
      <div className="flex items-center gap-4">
        <div className="flex items-center gap-2.5">
          <div className="h-9 w-9 rounded-lg bg-gradient-to-br from-primary-500 to-accent-500 flex items-center justify-center shadow-lg shadow-cyan-500/20">
            <Cpu className="w-5 h-5 text-white" />
          </div>
          <div>
            <h1 className="text-sm font-bold tracking-tight text-white flex items-center gap-2 font-mono">
              AUTONOMA <span className="text-[10px] px-1.5 py-0.5 rounded bg-primary-950 border border-primary-500/40 text-primary-300 font-sans">RESEARCH AGENT</span>
            </h1>
            <p className="text-[11px] text-slate-400">Autonomous Test Generation & Self-Healing Platform</p>
          </div>
        </div>

        {/* Repository Switcher */}
        <div className="hidden md:flex items-center gap-2 pl-6 border-l border-border">
          <span className="text-xs text-slate-400 font-medium">Repository:</span>
          <select
            value={selectedRepo?.id || ""}
            onChange={(e) => {
              const r = repositories.find((x) => x.id === e.target.value);
              if (r) selectRepository(r);
            }}
            className="bg-surface-raised border border-border hover:border-slate-600 rounded-md px-3 py-1.5 text-xs font-medium text-slate-200 focus:outline-none focus:ring-1 focus:ring-primary-500 max-w-[220px] truncate"
          >
            {repositories.map((repo) => (
              <option key={repo.id} value={repo.id}>
                {repo.name} ({repo.primary_language})
              </option>
            ))}
          </select>

          {selectedRepo && (
            <StatusBadge status={selectedRepo.status} size="sm" />
          )}
        </div>
      </div>

      {/* Actions & Telemetry */}
      <div className="flex items-center gap-3">
        {/* Backend Connectivity Status */}
        <div className="hidden sm:flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-slate-900 border border-border text-xs text-slate-400">
          <span className={`h-2 w-2 rounded-full ${serverHealthy ? "bg-emerald-400 shadow-sm shadow-emerald-400" : "bg-rose-400"}`} />
          <span className="text-[11px] font-mono">{serverHealthy ? "Engine Connected" : "Engine Offline"}</span>
        </div>

        <button
          onClick={onRefresh}
          className="p-1.5 rounded-lg border border-border hover:bg-surface-raised text-slate-400 hover:text-slate-200 transition-colors"
          title="Refresh Data"
        >
          <RefreshCw className="w-4 h-4" />
        </button>

        {/* Primary Pipeline Trigger */}
        <button
          onClick={onRunPipeline}
          disabled={!selectedRepo || isRunningPipeline}
          className="flex items-center gap-2 px-3.5 py-1.5 rounded-lg bg-gradient-to-r from-primary-500 to-cyan-600 hover:from-primary-400 hover:to-cyan-500 text-slate-950 font-semibold text-xs transition-all shadow-md shadow-cyan-900/30 disabled:opacity-50 disabled:cursor-not-allowed"
        >
          {isRunningPipeline ? (
            <>
              <RefreshCw className="w-3.5 h-3.5 animate-spin text-slate-950" />
              <span>Pipeline Running...</span>
            </>
          ) : (
            <>
              <Sparkles className="w-3.5 h-3.5 text-slate-950" />
              <span>Run Autonomous Pipeline</span>
            </>
          )}
        </button>
      </div>
    </header>
    {pendingRepo && (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4" role="dialog" aria-modal="true" aria-labelledby="unfinished-repository-title">
        <div className="w-full max-w-md rounded-xl border border-amber-500/30 bg-surface p-5 shadow-2xl shadow-black/50">
          <div className="flex items-start justify-between gap-4">
            <div>
              <div className="flex items-center gap-2 text-amber-300">
                <AlertTriangle className="w-5 h-5" />
                <h2 id="unfinished-repository-title" className="text-sm font-bold">Analysis is not complete</h2>
              </div>
              <p className="mt-3 text-xs leading-relaxed text-slate-300">
                <span className="font-semibold text-white">{pendingRepo.name}</span> is currently
                <span className="mx-1 font-mono text-amber-300">{pendingRepo.status}</span>.
                Some pages, features, and test cases may not be available yet. Do you want to proceed?
              </p>
            </div>
            <button type="button" onClick={() => setPendingRepo(null)} className="text-slate-500 hover:text-slate-200" aria-label="Close dialog">
              <X className="w-4 h-4" />
            </button>
          </div>
          <div className="mt-5 flex justify-end gap-2">
            <button type="button" onClick={() => setPendingRepo(null)} className="rounded-lg border border-border px-3 py-2 text-xs font-semibold text-slate-300 hover:bg-surface-raised">
              Cancel
            </button>
            <button type="button" onClick={proceedWithPendingRepository} className="rounded-lg bg-amber-500 px-3 py-2 text-xs font-semibold text-slate-950 hover:bg-amber-400">
              Proceed anyway
            </button>
          </div>
        </div>
      </div>
    )}
    </>
  );
};
