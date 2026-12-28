import React, { useState } from "react";
import { PipelineResult, Repository } from "../types/api";
import { api } from "../services/api";
import { StatusBadge } from "../components/StatusBadge";
import {
  GitBranch, FolderGit2, Trash2, CheckCircle2, AlertTriangle, X
} from "lucide-react";

interface ReposPageProps {
  repositories: Repository[];
  selectedRepo: Repository | null;
  onSelectRepo: (repo: Repository) => void;
  onRefresh: () => Promise<void>;
  onNavigateToTab: (tab: "execution" | "repair", proposalId?: string) => void;
}

const formatTestSummary = (pipeline: PipelineResult) => {
  const summary = pipeline.test_summary;
  return summary
    ? ` Test results: ${summary.passed} passed, ${summary.failed} failed, ${summary.errored} errored, ${summary.skipped} skipped (${summary.total} total).`
    : "";
};

export const ReposPage: React.FC<ReposPageProps> = ({
  repositories,
  selectedRepo,
  onSelectRepo,
  onRefresh,
  onNavigateToTab,
}) => {
  const [file, setFile] = useState<File | null>(null);
  const [gitUrl, setGitUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<{ id: string; name: string } | null>(null);
  const [deleteConfirmation, setDeleteConfirmation] = useState("");
  const [deleteLoading, setDeleteLoading] = useState(false);
  const [deleteError, setDeleteError] = useState("");

  const handleImport = async (e: React.FormEvent) => {
    e.preventDefault();
    const repositoryUrl = gitUrl.trim();

    if (!file && !repositoryUrl) {
      setError(
        "Select a .zip archive or enter a Git repository URL. You may provide both only for the same project; different projects cannot be analyzed together.",
      );
      return;
    }
    if (file && !file.name.toLowerCase().endsWith(".zip")) {
      setError("The selected file must be a .zip archive.");
      return;
    }

    setLoading(true);
    setError("");
    setSuccess("");

    const importedRepositories: Repository[] = [];
    const successMessages: string[] = [];
    const errors: string[] = [];
    let navigateToTab: "execution" | "repair" | null = null;
    let navigateToProposalId: string | undefined;

    try {
      if (file && repositoryUrl) {
        try {
          const archiveName = file.name.replace(/\.zip$/i, "");
          const repo = await api.importRepositoryPair(file, repositoryUrl, archiveName);
          importedRepositories.push(repo);
          const pipeline = await api.runFullPipeline(repo.id);
          if (pipeline.status === "FAILED") {
            throw new Error(pipeline.error || "The autonomous pipeline failed");
          }
          navigateToTab = pipeline.repair_proposal_id ? "repair" : "execution";
          navigateToProposalId = pipeline.repair_proposal_id;
          successMessages.push(
            pipeline.status === "NEEDS_HUMAN_REVIEW"
              ? `The ZIP and Git sources matched. '${repo.name}' was processed, but repairs were paused: ${pipeline.repair_blocked_reason || "human review is required"}.${formatTestSummary(pipeline)}`
              : pipeline.status === "AWAITING_APPROVAL"
                ? `The ZIP and Git sources matched. '${repo.name}' was processed and a repair is waiting for your approval.${formatTestSummary(pipeline)}`
              : `The ZIP and Git sources matched. '${repo.name}' was imported and processed as one project.${formatTestSummary(pipeline)}`,
          );
        } catch (err: unknown) {
          const message = err instanceof Error ? err.message : "Import failed";
          errors.push(`Project identity check: ${message}`);
        }
      } else if (file) {
        const archiveName = file.name.replace(/\.zip$/i, "");
        try {
          const repo = await api.uploadZip(file, archiveName);
          importedRepositories.push(repo);
          const pipeline = await api.runFullPipeline(repo.id);
          if (pipeline.status === "FAILED") {
            throw new Error(pipeline.error || "The autonomous pipeline failed");
          }
          navigateToTab = pipeline.repair_proposal_id ? "repair" : "execution";
          navigateToProposalId = pipeline.repair_proposal_id;
          successMessages.push(
            pipeline.status === "NEEDS_HUMAN_REVIEW"
              ? `ZIP repository '${repo.name}' was processed, but repairs were paused: ${pipeline.repair_blocked_reason || "human review is required"}.${formatTestSummary(pipeline)}`
              : pipeline.status === "AWAITING_APPROVAL"
                ? `ZIP repository '${repo.name}' was processed and a repair is waiting for your approval.${formatTestSummary(pipeline)}`
              : `ZIP repository '${repo.name}' was uploaded, analyzed, and processed.${formatTestSummary(pipeline)}`,
          );
        } catch (err: unknown) {
          const message = err instanceof Error ? err.message : "Import failed";
          errors.push(`ZIP import: ${message}`);
        }
      } else if (repositoryUrl) {
        const urlName = repositoryUrl.replace(/\/+$/, "").split("/").pop()?.replace(/\.git$/i, "") || "git-repo";
        try {
          const repo = await api.importGit(urlName, repositoryUrl);
          importedRepositories.push(repo);
          const pipeline = await api.runFullPipeline(repo.id);
          if (pipeline.status === "FAILED") {
            throw new Error(pipeline.error || "The autonomous pipeline failed");
          }
          navigateToTab = pipeline.repair_proposal_id ? "repair" : "execution";
          navigateToProposalId = pipeline.repair_proposal_id;
          successMessages.push(
            pipeline.status === "NEEDS_HUMAN_REVIEW"
              ? `Git repository '${repo.name}' was analyzed, but repairs were paused: ${pipeline.repair_blocked_reason || "human review is required"}.${formatTestSummary(pipeline)}`
              : pipeline.status === "AWAITING_APPROVAL"
                ? `Git repository '${repo.name}' was processed and a repair is waiting for your approval.${formatTestSummary(pipeline)}`
              : `Git repository '${repo.name}' was cloned, analyzed, and processed.${formatTestSummary(pipeline)}`,
          );
        } catch (err: unknown) {
          const message = err instanceof Error ? err.message : "Import failed";
          errors.push(`Git repository processing: ${message}`);
        }
      }

      setSuccess(successMessages.join(" "));
      setError(errors.join(" "));
      if (importedRepositories.length > 0) {
        if (file && importedRepositories.some((repo) => repo.source_type === "zip")) {
          setFile(null);
        }
        if (repositoryUrl && importedRepositories.length > 0) {
          setGitUrl("");
        }
        onSelectRepo(importedRepositories[0]);
        await onRefresh();
        if (navigateToTab) {
          onNavigateToTab(navigateToTab, navigateToProposalId);
        }
      }
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (id: string, repoName: string) => {
    setDeleteTarget({ id, name: repoName });
    setDeleteConfirmation("");
    setDeleteError("");
  };

  const confirmDelete = async () => {
    if (!deleteTarget || deleteConfirmation !== "DELETE") return;
    setDeleteLoading(true);
    setDeleteError("");
    try {
      const result = await api.deleteRepository(deleteTarget.id);
      setSuccess(
        !result.repository_deleted
          ? `Repository '${deleteTarget.name}' was already deleted.`
          : result.storage_deleted
          ? `Repository '${deleteTarget.name}' and its stored files were deleted.`
          : `Repository '${deleteTarget.name}' and its workflow data were deleted. Source files outside AUTONOMA's managed storage were left untouched.`,
      );
      setDeleteTarget(null);
      setDeleteConfirmation("");
      onRefresh();
    } catch (err: unknown) {
      setDeleteError(err instanceof Error ? err.message : "Unable to delete this repository.");
    } finally {
      setDeleteLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-white tracking-tight">Repository Management</h2>
        <p className="text-xs text-slate-400 mt-1">
          Import source code archives or remote Git repositories with automated sanitization, framework detection, and security sandboxing.
        </p>
      </div>

      {/* Import Form Card */}
      <div className="rounded-xl border border-border bg-surface p-5">
        <div className="border-b border-border pb-3 mb-4">
          <h3 className="text-sm font-semibold text-slate-200">Import a Repository</h3>
          <p className="mt-1 text-xs text-slate-400">
            Provide a ZIP archive or Git URL. You may provide both only for the same project; AUTONOMA compares their files and analyzes the project once.
          </p>
        </div>

        {error && (
          <div className="mb-4 p-3 rounded-lg bg-rose-950/40 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {success && (
          <div className="mb-4 p-3 rounded-lg bg-emerald-950/40 border border-emerald-500/30 text-emerald-300 text-xs flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>{success}</span>
          </div>
        )}

        <form onSubmit={handleImport} className="space-y-4">
          <div className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">ZIP File Archive</label>
              <input
                type="file"
                accept=".zip"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
                className="w-full bg-[#05080f] border border-border rounded-lg px-3 py-1.5 text-xs text-slate-400 file:mr-3 file:py-1 file:px-2.5 file:rounded file:border-0 file:text-xs file:bg-surface-raised file:text-primary-300 hover:file:bg-slate-700"
              />
            </div>
            <div>
              <label className="flex items-center gap-1.5 text-xs font-medium text-slate-300 mb-1">
                <GitBranch className="w-3.5 h-3.5" />
                GitHub / Git Repository URL
              </label>
              <input
                type="text"
                value={gitUrl}
                onChange={(e) => setGitUrl(e.target.value)}
                placeholder="https://github.com/org/repo"
                className="w-full bg-[#05080f] border border-border rounded-lg px-3 py-2 text-xs text-slate-200 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
          </div>

          {deleteTarget && (
            <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4" role="dialog" aria-modal="true">
              <div className="w-full max-w-md rounded-xl border border-rose-500/30 bg-surface p-5 shadow-2xl">
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <div className="flex items-center gap-2 text-rose-300">
                      <Trash2 className="w-5 h-5" />
                      <h3 className="text-sm font-bold">Delete repository</h3>
                    </div>
                    <p className="mt-3 text-xs leading-relaxed text-slate-300">
                      This permanently deletes <span className="font-semibold text-white">{deleteTarget.name}</span>,
                      including completed analysis, generated tests, and execution data. Files are deleted only
                      when stored inside AUTONOMA's managed repository directory; files elsewhere are preserved.
                    </p>
                  </div>
                  <button type="button" onClick={() => { setDeleteTarget(null); setDeleteError(""); }} className="text-slate-500 hover:text-slate-200" aria-label="Close delete dialog">
                    <X className="w-4 h-4" />
                  </button>
                </div>
                <label htmlFor="delete-confirmation" className="block mt-5 text-xs font-medium text-slate-300">
                  Type <span className="font-mono font-bold text-rose-300">DELETE</span> to confirm
                </label>
                <input
                  id="delete-confirmation"
                  autoFocus
                  value={deleteConfirmation}
                  onChange={(event) => setDeleteConfirmation(event.target.value)}
                  onKeyDown={(event) => { if (event.key === "Enter") confirmDelete(); }}
                  placeholder="DELETE"
                  className="mt-2 w-full rounded-lg border border-border bg-[#05080f] px-3 py-2 text-xs font-mono text-slate-100 focus:outline-none focus:ring-1 focus:ring-rose-500"
                />
                {deleteError && (
                  <p role="alert" className="mt-2 text-xs text-rose-300">{deleteError}</p>
                )}
                <div className="mt-5 flex justify-end gap-2">
                  <button type="button" onClick={() => { setDeleteTarget(null); setDeleteError(""); }} className="rounded-lg border border-border px-3 py-2 text-xs font-semibold text-slate-300 hover:bg-surface-raised">
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={confirmDelete}
                    disabled={deleteConfirmation !== "DELETE" || deleteLoading}
                    className="rounded-lg bg-rose-600 px-3 py-2 text-xs font-semibold text-white hover:bg-rose-500 disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    {deleteLoading ? "Deleting..." : "Delete permanently"}
                  </button>
                </div>
              </div>
            </div>
          )}

          <div className="flex items-center justify-between pt-2">
            <span className="text-[11px] text-slate-500 flex items-center gap-1">
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
              ZIP files are safely extracted; Git repositories are shallow-cloned.
            </span>
            <button
              type="submit"
              disabled={loading}
              className="px-4 py-2 rounded-lg bg-primary-500 hover:bg-primary-400 text-slate-950 text-xs font-semibold transition-all disabled:opacity-50"
            >
              {loading ? "Extracting, analyzing & testing..." : "Import & Run Pipeline"}
            </button>
          </div>
        </form>
      </div>

      {/* Repositories Grid */}
      <div className="space-y-3">
        <h3 className="text-sm font-semibold text-slate-200">Available Repositories ({repositories.length})</h3>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {repositories.map((repo) => {
            const isSelected = selectedRepo?.id === repo.id;
            return (
              <div
                key={repo.id}
                onClick={() => onSelectRepo(repo)}
                className={`p-4 rounded-xl border transition-all cursor-pointer flex flex-col justify-between ${
                  isSelected
                    ? "bg-surface border-primary-500/50 shadow-md shadow-cyan-950"
                    : "bg-surface hover:bg-surface-raised border-border"
                }`}
              >
                <div>
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-xs font-mono uppercase text-slate-400 flex items-center gap-1.5">
                      <FolderGit2 className="w-3.5 h-3.5 text-primary-400" />
                      {repo.source_type}
                    </span>
                    <StatusBadge status={repo.status} size="sm" />
                  </div>

                  <h4 className="text-sm font-bold text-white tracking-tight">{repo.name}</h4>
                  <p className="text-xs text-slate-400 mt-1 line-clamp-2">{repo.description || "No description provided."}</p>
                </div>

                <div className="mt-4 pt-3 border-t border-border flex items-center justify-between text-xs text-slate-400">
                  <div className="flex items-center gap-3">
                    <span className="font-mono text-slate-300">{repo.total_files} files</span>
                    <span className="font-mono text-slate-500">{repo.total_lines_of_code} LOC</span>
                  </div>

                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      handleDelete(repo.id, repo.name);
                    }}
                    className="p-1 text-slate-500 hover:text-rose-400 transition-colors"
                    title="Delete Repository"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
