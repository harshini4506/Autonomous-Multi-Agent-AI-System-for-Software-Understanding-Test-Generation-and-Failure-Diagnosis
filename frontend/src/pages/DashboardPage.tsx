import React, { useEffect, useState } from "react";
import {
  Repository,
  RepositoryAnalysis,
  TestExecution,
  TestCase,
} from "../types/api";
import { api } from "../services/api";
import { StatusBadge } from "../components/StatusBadge";
import {
  Activity,
  AlertTriangle,
  Code2,
  FlaskConical,
  FolderGit2,
  PlayCircle,
  Server,
  TrendingUp,
} from "lucide-react";

interface DashboardPageProps {
  repositories: Repository[];
  selectedRepo: Repository | null;
  executions: TestExecution[];
  tests: TestCase[];
  onNavigate: (tab: any) => void;
  onRunPipeline: () => void;
}

interface MetricCardProps {
  label: string;
  value: string | number;
  detail: string;
  icon: React.ReactNode;
  accent: string;
}

const MetricCard: React.FC<MetricCardProps> = ({
  label,
  value,
  detail,
  icon,
  accent,
}) => (
  <div className="rounded-xl border border-border bg-surface p-4">
    <div className="flex items-center justify-between text-slate-400 mb-2">
      <span className="text-xs font-medium">{label}</span>
      {icon}
    </div>
    <div className={`text-2xl font-bold font-mono ${accent}`}>{value}</div>
    <p className="text-[11px] text-slate-500 mt-1">{detail}</p>
  </div>
);

export const DashboardPage: React.FC<DashboardPageProps> = ({
  repositories,
  selectedRepo,
  executions,
  tests,
  onNavigate,
  onRunPipeline,
}) => {
  const [analysis, setAnalysis] = useState<RepositoryAnalysis | null>(null);
  const [analysisError, setAnalysisError] = useState("");
  const repoId = selectedRepo?.id;
  const latestExec = executions[0];
  const validTests = tests.filter((test) => test.syntax_valid).length;
  const failedResults =
    latestExec?.results.filter((result) =>
      ["FAILED", "ERROR"].includes(result.status),
    ) ?? [];
  const testCategories = tests.reduce<Record<string, number>>((counts, test) => {
    counts[test.category] = (counts[test.category] ?? 0) + 1;
    return counts;
  }, {});

  useEffect(() => {
    let active = true;
    setAnalysis(null);
    setAnalysisError("");

    if (!repoId) return () => {
      active = false;
    };

    api
      .getAnalysis(repoId)
      .then((result) => {
        if (active) setAnalysis(result);
      })
      .catch((error: unknown) => {
        if (active) {
          setAnalysisError(
            error instanceof Error ? error.message : "Unable to load project analysis.",
          );
        }
      });

    return () => {
      active = false;
    };
  }, [repoId]);

  const passRate =
    latestExec && latestExec.total_tests > 0
      ? `${Math.round((latestExec.passed_tests / latestExec.total_tests) * 100)}%`
      : "—";

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-border bg-gradient-to-r from-surface to-[#0e1726] p-6 shadow-xl">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-2">
              <span className="text-xs font-mono uppercase tracking-wider text-primary-400">
                Application Overview
              </span>
              {selectedRepo && <StatusBadge status={selectedRepo.status} size="sm" />}
            </div>
            <h2 className="text-2xl font-bold text-white tracking-tight">
              {selectedRepo?.name ?? "Select a project"}
            </h2>
            <p className="text-sm text-slate-400 mt-2 max-w-2xl">
              {selectedRepo
                ? selectedRepo.description || "Project inventory and latest test health."
                : "Choose a repository to see its source inventory, analysis, and test results."}
            </p>
            {selectedRepo && (
              <div className="flex flex-wrap gap-2 mt-3 text-[11px]">
                <span className="rounded border border-border bg-surface-raised px-2 py-1 text-slate-300">
                  {selectedRepo.primary_language || "Language not detected"}
                </span>
                {(selectedRepo.detected_frameworks ?? []).map((framework) => (
                  <span
                    key={framework}
                    className="rounded border border-border bg-surface-raised px-2 py-1 text-slate-300"
                  >
                    {framework}
                  </span>
                ))}
                <span className="rounded border border-border bg-surface-raised px-2 py-1 text-slate-400">
                  {repositories.length} {repositories.length === 1 ? "project" : "projects"} in workspace
                </span>
              </div>
            )}
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              onClick={() => onNavigate("explorer")}
              disabled={!selectedRepo}
              className="px-3.5 py-2 rounded-lg border border-border hover:bg-surface-raised text-xs font-medium text-slate-300 transition-colors disabled:opacity-50"
            >
              Browse Project
            </button>
            <button
              onClick={onRunPipeline}
              disabled={!selectedRepo}
              className="px-4 py-2 rounded-lg bg-primary-500 hover:bg-primary-400 text-slate-950 text-xs font-semibold shadow-lg shadow-cyan-950 transition-all flex items-center gap-2 disabled:opacity-50"
            >
              <PlayCircle className="w-3.5 h-3.5" />
              <span>Analyze & Test</span>
            </button>
          </div>
        </div>
      </section>

      <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
        <MetricCard
          label="Source Files"
          value={selectedRepo?.total_files ?? "—"}
          detail={
            selectedRepo
              ? `${selectedRepo.total_lines_of_code.toLocaleString()} lines analyzed`
              : "Select a project"
          }
          icon={<FolderGit2 className="w-4 h-4 text-blue-400" />}
          accent="text-white"
        />
        <MetricCard
          label="Detected APIs"
          value={analysis?.detected_apis.length ?? "—"}
          detail="Routes found in the selected project"
          icon={<Server className="w-4 h-4 text-violet-400" />}
          accent="text-violet-300"
        />
        <MetricCard
          label="Generated Test Cases"
          value={tests.length}
          detail={`${validTests} syntax-valid · ${tests.length - validTests} invalid`}
          icon={<FlaskConical className="w-4 h-4 text-primary-400" />}
          accent="text-white"
        />
        <MetricCard
          label="Latest Run Pass Rate"
          value={passRate}
          detail={
            latestExec
              ? `${latestExec.passed_tests} passed · ${latestExec.failed_tests} failed · ${latestExec.errored_tests} errors`
              : "No test execution recorded"
          }
          icon={<Activity className="w-4 h-4 text-emerald-400" />}
          accent="text-emerald-300"
        />
        <MetricCard
          label="Latest Line Coverage"
          value={latestExec ? `${latestExec.line_coverage_pct}%` : "—"}
          detail={
            latestExec
              ? `Measured in the latest run · ${latestExec.duration_seconds}s`
              : "Run tests to measure coverage"
          }
          icon={<TrendingUp className="w-4 h-4 text-cyan-400" />}
          accent="text-cyan-300"
        />
      </section>

      <section className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <div className="rounded-xl border border-border bg-surface p-5">
          <div className="flex items-center gap-2 mb-4">
            <Code2 className="w-4 h-4 text-primary-400" />
            <div>
              <h3 className="text-sm font-semibold text-slate-200">What We Found</h3>
              <p className="text-xs text-slate-500">Analysis results for this application</p>
            </div>
          </div>

          {!analysis && (
            <p className="text-sm text-slate-400">
              {analysisError
                ? `Project analysis is not available: ${analysisError}`
                : "Loading project analysis…"}
            </p>
          )}
          {analysis && (
            <div className="space-y-4">
              <p className="text-sm text-slate-300">
                {analysis.architecture_summary || analysis.overview}
              </p>
              <div>
                <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">
                  Key functionality ({analysis.detected_functionalities.length})
                </h4>
                {analysis.detected_functionalities.length ? (
                  <ul className="space-y-2">
                    {analysis.detected_functionalities.slice(0, 5).map((item, index) => (
                      <li key={`${item.target_file}-${item.name}-${index}`} className="text-xs">
                        <span className="text-slate-200">{item.name}</span>
                        <span className="text-slate-500"> — {item.description}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-xs text-slate-500">No functionality was identified yet.</p>
                )}
              </div>
              <div>
                <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">
                  API routes ({analysis.detected_apis.length})
                </h4>
                {analysis.detected_apis.length ? (
                  <ul className="space-y-1">
                    {analysis.detected_apis.slice(0, 5).map((route, index) => (
                      <li key={`${route.method}-${route.path}-${index}`} className="text-xs font-mono text-cyan-300">
                        {route.method} {route.path}
                        <span className="text-slate-500"> · {route.handler}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-xs text-slate-500">No API routes detected.</p>
                )}
              </div>
              {analysis.uncertainty_warnings.length > 0 && (
                <div className="rounded-lg border border-amber-500/20 bg-amber-950/20 p-3">
                  <h4 className="flex items-center gap-2 text-xs font-semibold text-amber-300 mb-2">
                    <AlertTriangle className="w-3.5 h-3.5" />
                    Analysis warnings ({analysis.uncertainty_warnings.length})
                  </h4>
                  <ul className="space-y-1">
                    {analysis.uncertainty_warnings.slice(0, 3).map((warning, index) => (
                      <li key={`${index}-${warning}`} className="text-xs text-amber-100/70">
                        {warning}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-border bg-surface p-5">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-sm font-semibold text-slate-200">Latest Test Run</h3>
              <p className="text-xs text-slate-500">Actual results from the most recent execution</p>
            </div>
            {latestExec && <StatusBadge status={latestExec.status} size="sm" />}
          </div>

          {!latestExec ? (
            <div className="rounded-lg border border-dashed border-border p-6 text-center">
              <p className="text-sm text-slate-400">No test run is available for this project.</p>
              <button
                onClick={() => onNavigate("execution")}
                className="mt-3 text-xs text-primary-300 hover:text-primary-200"
              >
                Open test execution
              </button>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                {[
                  ["Passed", latestExec.passed_tests, "text-emerald-300"],
                  ["Failed", latestExec.failed_tests, "text-rose-300"],
                  ["Errors", latestExec.errored_tests, "text-amber-300"],
                  ["Skipped", latestExec.skipped_tests, "text-slate-300"],
                ].map(([label, count, color]) => (
                  <div key={label} className="rounded-lg bg-surface-raised p-3">
                    <p className="text-[11px] text-slate-500">{label}</p>
                    <p className={`mt-1 text-lg font-mono font-bold ${color}`}>{count}</p>
                  </div>
                ))}
              </div>

              {failedResults.length ? (
                <div>
                  <h4 className="text-xs font-semibold text-rose-300 mb-2">
                    Failed or errored cases ({failedResults.length})
                  </h4>
                  <ul className="space-y-2 max-h-52 overflow-y-auto">
                    {failedResults.slice(0, 8).map((result) => (
                      <li key={result.id} className="rounded-lg border border-rose-500/20 bg-rose-950/10 p-3">
                        <p className="text-xs font-mono text-slate-200">{result.test_name}</p>
                        <p className="text-[11px] text-rose-300 mt-1">
                          {result.error_message || result.status}
                        </p>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : (
                <p className="text-xs text-emerald-300">
                  No failed or errored test cases in this run.
                </p>
              )}
            </div>
          )}
        </div>
      </section>

      <section className="rounded-xl border border-border bg-surface p-5">
        <div className="flex items-center justify-between mb-3">
          <div>
            <h3 className="text-sm font-semibold text-slate-200">Generated Test Coverage</h3>
            <p className="text-xs text-slate-500">Cases grouped by their actual planned category</p>
          </div>
          <button
            onClick={() => onNavigate("generation")}
            disabled={!tests.length}
            className="text-xs text-primary-300 hover:text-primary-200 disabled:opacity-50"
          >
            View test cases
          </button>
        </div>
        {tests.length ? (
          <div className="flex flex-wrap gap-2">
            {Object.entries(testCategories).map(([category, count]) => (
              <span
                key={category}
                className="rounded-lg border border-border bg-surface-raised px-3 py-2 text-xs text-slate-300"
              >
                <span className="capitalize">{category}</span>
                <span className="ml-2 font-mono text-white">{count}</span>
              </span>
            ))}
          </div>
        ) : (
          <p className="text-sm text-slate-400">
            No test cases have been generated for the latest plan yet.
          </p>
        )}
      </section>
    </div>
  );
};
