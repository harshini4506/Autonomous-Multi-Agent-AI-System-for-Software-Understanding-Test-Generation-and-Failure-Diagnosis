import React, { useState } from "react";
import { Repository } from "../types/api";
import { api } from "../services/api";
import { StatusBadge } from "../components/StatusBadge";
import {
  UploadCloud, GitBranch, FolderGit2, Trash2,
  CheckCircle2, AlertTriangle, FileCode, Play, Sparkles, X
} from "lucide-react";

interface ReposPageProps {
  repositories: Repository[];
  selectedRepo: Repository | null;
  onSelectRepo: (repo: Repository) => void;
  onRefresh: () => void;
}

export const ReposPage: React.FC<ReposPageProps> = ({
  repositories,
  selectedRepo,
  onSelectRepo,
  onRefresh,
}) => {
  const [activeTab, setActiveTab] = useState<"upload" | "git">("upload");
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("");
  const [gitUrl, setGitUrl] = useState("");
  const [gitBranch, setGitBranch] = useState("main");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<{ id: string; name: string } | null>(null);
  const [deleteConfirmation, setDeleteConfirmation] = useState("");
  const [deleteLoading, setDeleteLoading] = useState(false);

  const handleUploadZip = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) {
      setError("Please select a .zip archive to upload");
      return;
    }
    setLoading(true);
    setError("");
    setSuccess("");
    try {
      const repo = await api.uploadZip(file, name || file.name.replace(".zip", ""));
      const pipeline = await api.runFullPipeline(repo.id);
      if (pipeline.status === "FAILED") {
        throw new Error(pipeline.error || "The autonomous pipeline failed");
      }
      setSuccess(
        pipeline.status === "NEEDS_HUMAN_REVIEW"
          ? `Repository '${repo.name}' was processed, but repairs were paused: ${pipeline.repair_blocked_reason}`
          : `Repository '${repo.name}' was uploaded, analyzed, and processed through test generation.`,
      );
      setFile(null);
      setName("");
      onRefresh();
      onSelectRepo(repo);
    } catch (err: any) {
      setError(err.message || "Failed to upload archive");
    } finally {
      setLoading(false);
    }
  };

  const handleImportGit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!gitUrl) {
      setError("Please provide a valid Git URL");
      return;
    }
    setLoading(true);
    setError("");
    setSuccess("");
    try {
      const repoName = name || gitUrl.split("/").pop()?.replace(".git", "") || "git-repo";
      const repo = await api.importGit(repoName, gitUrl, gitBranch);
      setSuccess(`Repository '${repo.name}' cloned successfully!`);
      setGitUrl("");
      setName("");
      onRefresh();
      onSelectRepo(repo);
    } catch (err: any) {
      setError(err.message || "Failed to clone repository");
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (id: string, repoName: string) => {
    setDeleteTarget({ id, name: repoName });
    setDeleteConfirmation("");
  };

  const confirmDelete = async () => {
    if (!deleteTarget || deleteConfirmation !== "DELETE") return;
    setDeleteLoading(true);
    try {
      await api.deleteRepository(deleteTarget.id);
      setDeleteTarget(null);
      setDeleteConfirmation("");
      onRefresh();
    } catch (err: any) {
      alert(`Delete failed: ${err.message}`);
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
        <div className="flex items-center gap-3 border-b border-border pb-3 mb-4">
          <button
            onClick={() => { setActiveTab("upload"); setError(""); setSuccess(""); }}
            className={`flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
              activeTab === "upload"
                ? "bg-primary-500/10 text-primary-300 border border-primary-500/30"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <UploadCloud className="w-3.5 h-3.5" />
            <span>Upload ZIP Archive</span>
          </button>
          <button
            onClick={() => { setActiveTab("git"); setError(""); setSuccess(""); }}
            className={`flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
              activeTab === "git"
                ? "bg-primary-500/10 text-primary-300 border border-primary-500/30"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <GitBranch className="w-3.5 h-3.5" />
            <span>Import from Git URL</span>
          </button>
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

        {activeTab === "upload" ? (
          <form onSubmit={handleUploadZip} className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Repository Name (Optional)</label>
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. My FastApi Service"
                  className="w-full bg-[#05080f] border border-border rounded-lg px-3 py-2 text-xs text-slate-200 focus:outline-none focus:ring-1 focus:ring-primary-500"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">ZIP File Archive</label>
                <input
                  type="file"
                  accept=".zip"
                  onChange={(e) => setFile(e.target.files?.[0] || null)}
                  className="w-full bg-[#05080f] border border-border rounded-lg px-3 py-1.5 text-xs text-slate-400 file:mr-3 file:py-1 file:px-2.5 file:rounded file:border-0 file:text-xs file:bg-surface-raised file:text-primary-300 hover:file:bg-slate-700"
                />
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
                          including completed analysis, generated tests, execution data, and stored files.
                        </p>
                      </div>
                      <button type="button" onClick={() => setDeleteTarget(null)} className="text-slate-500 hover:text-slate-200" aria-label="Close delete dialog">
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
                    <div className="mt-5 flex justify-end gap-2">
                      <button type="button" onClick={() => setDeleteTarget(null)} className="rounded-lg border border-border px-3 py-2 text-xs font-semibold text-slate-300 hover:bg-surface-raised">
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
            </div>

            <div className="flex items-center justify-between pt-2">
              <span className="text-[11px] text-slate-500 flex items-center gap-1">
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                Protected by Zip-Slip directory traversal & file size sanitizers (10000MB limit).
              </span>
              <button
                type="submit"
                disabled={loading}
                className="px-4 py-2 rounded-lg bg-primary-500 hover:bg-primary-400 text-slate-950 text-xs font-semibold transition-all disabled:opacity-50"
              >
                {loading ? "Analyzing & Generating Tests..." : "Upload & Run Pipeline"}
              </button>
            </div>
          </form>
        ) : (
          <form onSubmit={handleImportGit} className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div className="md:col-span-2">
                <label className="block text-xs font-medium text-slate-300 mb-1">Git Repository URL</label>
                <input
                  type="text"
                  value={gitUrl}
                  onChange={(e) => setGitUrl(e.target.value)}
                  placeholder="https://github.com/org/repo.git"
                  className="w-full bg-[#05080f] border border-border rounded-lg px-3 py-2 text-xs text-slate-200 focus:outline-none focus:ring-1 focus:ring-primary-500"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Branch</label>
                <input
                  type="text"
                  value={gitBranch}
                  onChange={(e) => setGitBranch(e.target.value)}
                  placeholder="main"
                  className="w-full bg-[#05080f] border border-border rounded-lg px-3 py-2 text-xs text-slate-200 focus:outline-none focus:ring-1 focus:ring-primary-500"
                />
              </div>
            </div>

            <div className="flex items-center justify-between pt-2">
              <span className="text-[11px] text-slate-500">
                Clones using shallow depth 1 inside disposable storage.
              </span>
              <button
                type="submit"
                disabled={loading}
                className="px-4 py-2 rounded-lg bg-primary-500 hover:bg-primary-400 text-slate-950 text-xs font-semibold transition-all disabled:opacity-50"
              >
                {loading ? "Cloning Repository..." : "Clone & Register"}
              </button>
            </div>
          </form>
        )}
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
