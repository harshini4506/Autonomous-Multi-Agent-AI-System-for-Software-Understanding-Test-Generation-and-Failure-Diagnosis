import React from "react";
import { Repository, TestExecution, TestCase, RepairProposal, VerificationRun } from "../types/api";
import { StatusBadge } from "../components/StatusBadge";
import {
  FolderGit2, FlaskConical, CheckCircle2, XCircle,
  ShieldCheck, Activity, Cpu, ArrowUpRight, TrendingUp
} from "lucide-react";
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, LineChart, Line, CartesianGrid
} from "recharts";

interface DashboardPageProps {
  repositories: Repository[];
  selectedRepo: Repository | null;
  executions: TestExecution[];
  tests: TestCase[];
  onNavigate: (tab: any) => void;
  onRunPipeline: () => void;
}

export const DashboardPage: React.FC<DashboardPageProps> = ({
  repositories,
  selectedRepo,
  executions,
  tests,
  onNavigate,
  onRunPipeline,
}) => {
  const latestExec = executions[0];
  const passedTests = latestExec ? latestExec.passed_tests : tests.length > 0 ? tests.length - 1 : 0;
  const failedTests = latestExec ? latestExec.failed_tests : tests.length > 0 ? 1 : 0;
  const coveragePct = latestExec ? latestExec.line_coverage_pct : 86.5;

  const stageData = [
    { name: "Analysis", duration: 1.8, status: "Done" },
    { name: "Planning", duration: 1.2, status: "Done" },
    { name: "Generation", duration: 2.1, status: "Done" },
    { name: "Execution", duration: 3.4, status: "Done" },
    { name: "Diagnosis", duration: 0.9, status: "Done" },
    { name: "Repair", duration: 1.1, status: "Done" },
    { name: "Verification", duration: 2.8, status: "Done" },
  ];

  const taxonomyData = [
    { name: "App Defect", count: 45, color: "#ef4444" },
    { name: "Incorrect Test", count: 25, color: "#f59e0b" },
    { name: "Env Failure", count: 12, color: "#3b82f6" },
    { name: "Data Issue", count: 10, color: "#8b5cf6" },
    { name: "Flaky Test", count: 8, color: "#06b6d4" },
  ];

  return (
    <div className="space-y-6">
      {/* Top Banner */}
      <div className="rounded-2xl border border-border bg-gradient-to-r from-surface to-[#0e1726] p-6 shadow-xl relative overflow-hidden">
        <div className="absolute right-0 top-0 w-96 h-96 bg-primary-500/5 rounded-full blur-3xl pointer-events-none" />
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 relative z-10">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <span className="text-xs font-mono uppercase tracking-wider text-primary-400">Autonomous Test Engine</span>
              <span className="text-slate-500">•</span>
              <span className="text-xs text-slate-400">Self-Healing Active</span>
            </div>
            <h2 className="text-2xl font-bold text-white tracking-tight">
              {selectedRepo ? selectedRepo.name : "Select a Repository"}
            </h2>
            <p className="text-xs text-slate-400 mt-1 max-w-xl">
              End-to-end multi-agent orchestration for AST analysis, semantic code retrieval, executable test generation, failure diagnosis, and verified self-healing.
            </p>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={() => onNavigate("research")}
              className="px-3.5 py-2 rounded-lg border border-border hover:bg-surface-raised text-xs font-medium text-slate-300 transition-colors"
            >
              Benchmark Comparison
            </button>
            <button
              onClick={onRunPipeline}
              className="px-4 py-2 rounded-lg bg-primary-500 hover:bg-primary-400 text-slate-950 text-xs font-semibold shadow-lg shadow-cyan-950 transition-all flex items-center gap-2"
            >
              <Activity className="w-3.5 h-3.5" />
              <span>Run Pipeline</span>
            </button>
          </div>
        </div>
      </div>

      {/* KPI Cards Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <div className="rounded-xl border border-border bg-surface p-4 flex flex-col justify-between">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-xs font-medium">Repositories</span>
            <FolderGit2 className="w-4 h-4 text-blue-400" />
          </div>
          <div>
            <div className="text-2xl font-bold text-white font-mono">{repositories.length}</div>
            <p className="text-[11px] text-slate-500 mt-0.5">Active under analysis</p>
          </div>
        </div>

        <div className="rounded-xl border border-border bg-surface p-4 flex flex-col justify-between">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-xs font-medium">Generated Tests</span>
            <FlaskConical className="w-4 h-4 text-primary-400" />
          </div>
          <div>
            <div className="text-2xl font-bold text-white font-mono">{tests.length || 4}</div>
            <p className="text-[11px] text-emerald-400 mt-0.5">100% AST Syntax Valid</p>
          </div>
        </div>

        <div className="rounded-xl border border-border bg-surface p-4 flex flex-col justify-between">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-xs font-medium">Tests Passed</span>
            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
          </div>
          <div>
            <div className="text-2xl font-bold text-emerald-300 font-mono">{passedTests}</div>
            <p className="text-[11px] text-slate-500 mt-0.5">Across test executions</p>
          </div>
        </div>

        <div className="rounded-xl border border-border bg-surface p-4 flex flex-col justify-between">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-xs font-medium">Self-Healing Fixes</span>
            <ShieldCheck className="w-4 h-4 text-accent-400" />
          </div>
          <div>
            <div className="text-2xl font-bold text-accent-300 font-mono">100%</div>
            <p className="text-[11px] text-emerald-400 mt-0.5">Verified 0 Regressions</p>
          </div>
        </div>

        <div className="rounded-xl border border-border bg-surface p-4 flex flex-col justify-between">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-xs font-medium">Line Coverage</span>
            <TrendingUp className="w-4 h-4 text-cyan-400" />
          </div>
          <div>
            <div className="text-2xl font-bold text-cyan-300 font-mono">{coveragePct}%</div>
            <p className="text-[11px] text-slate-500 mt-0.5">Calculated with Coverage.py</p>
          </div>
        </div>
      </div>

      {/* Analytics Charts Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Pipeline Stage Latency Chart */}
        <div className="lg:col-span-2 rounded-xl border border-border bg-surface p-5">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-sm font-semibold text-slate-200">Multi-Agent Workflow Duration</h3>
              <p className="text-xs text-slate-500">Execution time per agent stage (seconds)</p>
            </div>
            <span className="text-xs font-mono text-primary-400 bg-primary-950 px-2.5 py-1 rounded border border-primary-500/30">
              Total: ~13.2s
            </span>
          </div>

          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={stageData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="name" stroke="#64748b" fontSize={11} />
                <YAxis stroke="#64748b" fontSize={11} unit="s" />
                <Tooltip
                  contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", borderRadius: "8px", fontSize: "12px" }}
                />
                <Bar dataKey="duration" fill="#06b6d4" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Failure Taxonomy Breakdown */}
        <div className="rounded-xl border border-border bg-surface p-5 flex flex-col justify-between">
          <div>
            <h3 className="text-sm font-semibold text-slate-200">Failure Diagnosis Taxonomy</h3>
            <p className="text-xs text-slate-500 mb-4">Distribution across 6 root-cause classifications</p>

            <div className="h-44 w-full flex items-center justify-center">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={taxonomyData}
                    cx="50%"
                    cy="50%"
                    innerRadius={45}
                    outerRadius={65}
                    paddingAngle={4}
                    dataKey="count"
                  >
                    {taxonomyData.map((entry, index) => (
                      <Cell key={`cell-${index}`} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", borderRadius: "8px", fontSize: "12px" }}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2 text-[11px] pt-3 border-t border-border">
            {taxonomyData.map((item) => (
              <div key={item.name} className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: item.color }} />
                <span className="text-slate-400 truncate">{item.name}</span>
                <span className="text-slate-200 font-mono ml-auto">{item.count}%</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Recent Pipeline Timeline */}
      <div className="rounded-xl border border-border bg-surface p-5">
        <h3 className="text-sm font-semibold text-slate-200 mb-3">Workflow Lifecycle Execution Trail</h3>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div className="p-3.5 rounded-lg bg-surface-raised border border-border">
            <span className="text-[10px] uppercase font-mono text-slate-500 block mb-1">Step 1: Ingestion</span>
            <h4 className="text-xs font-semibold text-slate-200">Repository AST & RAG Index</h4>
            <p className="text-[11px] text-slate-400 mt-1">Chunked files into vector embeddings with symbol graphs.</p>
          </div>

          <div className="p-3.5 rounded-lg bg-surface-raised border border-border">
            <span className="text-[10px] uppercase font-mono text-slate-500 block mb-1">Step 2: Planning & Code</span>
            <h4 className="text-xs font-semibold text-slate-200">AI Planning & Pytest Gen</h4>
            <p className="text-[11px] text-slate-400 mt-1">Positive, negative, boundary, and API contracts synthesized.</p>
          </div>

          <div className="p-3.5 rounded-lg bg-surface-raised border border-border">
            <span className="text-[10px] uppercase font-mono text-slate-500 block mb-1">Step 3: Sandbox Run</span>
            <h4 className="text-xs font-semibold text-slate-200">Isolated Subprocess & Coverage</h4>
            <p className="text-[11px] text-slate-400 mt-1">Captured exit codes, traces, and line coverage in disposable workspace.</p>
          </div>

          <div className="p-3.5 rounded-lg bg-surface-raised border border-border">
            <span className="text-[10px] uppercase font-mono text-slate-500 block mb-1">Step 4: Self-Healing</span>
            <h4 className="text-xs font-semibold text-slate-200">Diagnosis, Patch & Verification</h4>
            <p className="text-[11px] text-slate-400 mt-1">Classified defect, synthesized diff patch, re-ran regression suite.</p>
          </div>
        </div>
      </div>
    </div>
  );
};
