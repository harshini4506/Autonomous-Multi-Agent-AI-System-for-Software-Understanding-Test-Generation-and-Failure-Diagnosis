import React from "react";
import { ArrowRight, ClipboardCheck, Code2, FlaskConical, FolderGit2, PlayCircle, ShieldCheck, Stethoscope, Wrench } from "lucide-react";
import type { TabKey } from "../components/Sidebar";
import { StatusBadge } from "../components/StatusBadge";
import type { Repository } from "../types/api";

interface DashboardPageProps {
  selectedRepo: Repository | null;
  onNavigate: (tab: TabKey) => void;
  onRunPipeline: () => void;
}

const workflow = [
  {
    name: "Understand",
    description: "Maps code and dependencies",
    icon: <Code2 className="h-4 w-4" />,
  },
  {
    name: "Plan",
    description: "Finds behaviors to test",
    icon: <ClipboardCheck className="h-4 w-4" />,
  },
  {
    name: "Generate",
    description: "Creates grounded tests",
    icon: <FlaskConical className="h-4 w-4" />,
  },
  {
    name: "Execute",
    description: "Runs tests in isolation",
    icon: <PlayCircle className="h-4 w-4" />,
  },
  {
    name: "Diagnose",
    description: "Explains test failures",
    icon: <Stethoscope className="h-4 w-4" />,
  },
  {
    name: "Repair",
    description: "Proposes a safe patch",
    icon: <Wrench className="h-4 w-4" />,
  },
  {
    name: "Verify",
    description: "Checks for regressions",
    icon: <ShieldCheck className="h-4 w-4" />,
  },
];

const capabilities = [
  {
    title: "Understand code",
    description:
      "Maps repository structure and builds source-grounded context for the agents.",
    icon: <Code2 className="h-4 w-4" />,
  },
  {
    title: "Generate reliable tests",
    description:
      "Plans behavioral checks and validates generated tests in an isolated workspace.",
    icon: <FlaskConical className="h-4 w-4" />,
  },
  {
    title: "Repair with safeguards",
    description:
      "Diagnoses failures, proposes focused changes, and verifies repairs for regressions.",
    icon: <ShieldCheck className="h-4 w-4" />,
  },
];

export const DashboardPage: React.FC<DashboardPageProps> = ({
  selectedRepo,
  onNavigate,
  onRunPipeline,
}) => {
  return (
    <div className="space-y-6">
      <section className="grid gap-5 rounded-2xl border border-border bg-gradient-to-br from-surface to-[#101b2c] p-6 shadow-xl lg:grid-cols-[1.4fr_0.9fr] lg:items-center">
        <div className="min-w-0">
          <p className="mb-2 text-xs font-semibold uppercase tracking-[0.16em] text-primary-300">
            AUTONOMA · Project workspace
          </p>
          <h2 className="max-w-2xl text-2xl font-bold tracking-tight text-white sm:text-3xl">
            Understand, test, and improve software with AI.
          </h2>
          <p className="mt-3 max-w-2xl text-sm leading-6 text-slate-300">
            AUTONOMA is an autonomous multi-agent software quality platform. It
            studies a codebase, creates evidence-based tests, diagnoses failures,
            and proposes carefully verified repairs.
          </p>
          <div className="mt-5 flex flex-wrap gap-2">
            <button
              onClick={onRunPipeline}
              disabled={!selectedRepo}
              className="inline-flex items-center gap-2 rounded-lg bg-primary-500 px-4 py-2.5 text-xs font-semibold text-slate-950 transition-colors hover:bg-primary-400 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <PlayCircle className="h-4 w-4" />
              Run project pipeline
            </button>
            <button
              onClick={() => onNavigate("repos")}
              className="inline-flex items-center gap-2 rounded-lg border border-border px-4 py-2.5 text-xs font-semibold text-slate-200 transition-colors hover:bg-surface-raised"
            >
              Manage projects
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        <div className="min-w-0 rounded-xl border border-border bg-background/60 p-4">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-400">
              <FolderGit2 className="h-4 w-4 text-primary-300" />
              Current repository
            </div>
            {selectedRepo && <StatusBadge status={selectedRepo.status} size="sm" />}
          </div>
          {selectedRepo ? (
            <>
              <h3 className="mt-4 truncate text-lg font-semibold text-white">
                {selectedRepo.name}
              </h3>
              <p className="mt-1 line-clamp-2 min-h-10 break-all text-xs leading-5 text-slate-400">
                {selectedRepo.description || "No repository description provided."}
              </p>
              <div className="mt-4 flex flex-wrap gap-2">
                <span className="rounded-md border border-border bg-surface-raised px-2.5 py-1 text-[11px] text-slate-300">
                  {selectedRepo.primary_language || "Language not detected"}
                </span>
                {(selectedRepo.detected_frameworks ?? []).slice(0, 3).map((framework) => (
                  <span
                    key={framework}
                    className="rounded-md border border-border bg-surface-raised px-2.5 py-1 text-[11px] text-slate-300"
                  >
                    {framework}
                  </span>
                ))}
              </div>
            </>
          ) : (
            <div className="mt-4">
              <h3 className="text-base font-semibold text-white">No repository selected</h3>
              <p className="mt-1 text-xs leading-5 text-slate-400">
                Add or select a repository to explore its code and start the pipeline.
              </p>
              <button
                onClick={() => onNavigate("repos")}
                className="mt-3 text-xs font-medium text-primary-300 hover:text-primary-200"
              >
                Open repositories
                <ArrowRight className="ml-1 inline h-3.5 w-3.5" />
              </button>
            </div>
          )}
        </div>
      </section>

      <section className="grid gap-3 md:grid-cols-3">
        {capabilities.map((capability) => (
          <article
            key={capability.title}
            className="rounded-xl border border-border bg-surface p-4"
          >
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary-500/10 text-primary-300">
              {capability.icon}
            </div>
            <h3 className="mt-3 text-sm font-semibold text-slate-100">
              {capability.title}
            </h3>
            <p className="mt-1 text-xs leading-5 text-slate-400">
              {capability.description}
            </p>
          </article>
        ))}
      </section>

      <section className="rounded-xl border border-border bg-surface p-5">
        <div className="mb-5">
          <p className="text-xs font-semibold uppercase tracking-wider text-primary-300">
            How it works
          </p>
          <h3 className="mt-1 text-base font-semibold text-white">
            Seven agents, one connected workflow
          </h3>
          <p className="mt-1 text-xs leading-5 text-slate-400">
            Each stage passes evidence to the next. Repairs are reviewed and verified before they are considered complete.
          </p>
        </div>
        <ol className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4 2xl:grid-cols-7">
          {workflow.map((step, index) => (
            <li
              key={step.name}
              className="flex items-start gap-3 rounded-lg border border-border/80 bg-surface-raised/60 p-3"
            >
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-primary-500/10 text-primary-300">
                {step.icon}
              </span>
              <div className="min-w-0">
                <p className="text-xs font-semibold text-slate-200">
                  <span className="mr-1.5 font-mono text-[10px] text-slate-500">
                    0{index + 1}
                  </span>
                  {step.name}
                </p>
                <p className="mt-1 text-[11px] leading-4 text-slate-400">
                  {step.description}
                </p>
              </div>
            </li>
          ))}
        </ol>
        <div className="mt-4 flex flex-wrap gap-2 border-t border-border pt-4">
          {["LLM-powered", "RAG-grounded", "AST code analysis", "Isolated test execution"].map((capability) => (
            <span
              key={capability}
              className="rounded-full border border-border bg-background/60 px-3 py-1 text-[10px] font-medium text-slate-400"
            >
              {capability}
            </span>
          ))}
        </div>
      </section>
    </div>
  );
};
