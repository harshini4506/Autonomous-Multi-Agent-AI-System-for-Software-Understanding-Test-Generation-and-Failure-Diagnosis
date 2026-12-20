import React, { useCallback, useState, useEffect } from "react";
import { Repository, RepositoryFile, KnowledgeGraphData, KnowledgeChunk } from "../types/api";
import { api } from "../services/api";
import { CodeViewer } from "../components/CodeViewer";
import { KnowledgeGraphView } from "../components/KnowledgeGraphView";
import {
  FileCode, Search, Database, Network, RefreshCw
} from "lucide-react";

interface ExplorerPageProps {
  repository: Repository | null;
}

export const ExplorerPage: React.FC<ExplorerPageProps> = ({ repository }) => {
  const [tab, setTab] = useState<"code" | "graph" | "rag">("code");
  const [files, setFiles] = useState<RepositoryFile[]>([]);
  const [selectedFile, setSelectedFile] = useState<RepositoryFile | null>(null);
  const [fileContent, setFileContent] = useState<string>("");
  const [graphData, setGraphData] = useState<KnowledgeGraphData>({ nodes: [], edges: [] });
  const [chunks, setChunks] = useState<KnowledgeChunk[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<any[]>([]);
  const [loadError, setLoadError] = useState("");
  const [refreshCount, setRefreshCount] = useState(0);
  const [loadedKey, setLoadedKey] = useState("");
  const repositoryId = repository?.id;
  const requestKey = `${repositoryId ?? ""}:${refreshCount}`;
  const loading = Boolean(repositoryId && loadedKey !== requestKey);
  const visibleFiles = loadedKey === requestKey ? files : [];
  const visibleSelectedFile =
    loadedKey === requestKey && selectedFile?.repository_id === repositoryId
      ? selectedFile
      : null;
  const visibleGraphData =
    loadedKey === requestKey ? graphData : { nodes: [], edges: [] };
  const visibleChunks = loadedKey === requestKey ? chunks : [];

  const handleSelectFile = useCallback(async (file: RepositoryFile) => {
    setSelectedFile(file);
    try {
      const fullFile = await api.getFile(file.repository_id, file.id);
      setFileContent(fullFile.content || "# Empty file");
    } catch {
      setFileContent("# Could not load file content");
    }
  }, []);

  useEffect(() => {
    if (!repositoryId) return;
    let cancelled = false;
    const loadRepositoryData = async () => {
      try {
        const [filesList, graph, chunkList] = await Promise.all([
          api.getFiles(repositoryId),
          api.getKnowledgeGraph(repositoryId).catch(() => ({ nodes: [], edges: [] })),
          api.getChunks(repositoryId).catch(() => []),
        ]);
        if (cancelled) return;
        setFiles(filesList);
        setGraphData(graph);
        setChunks(chunkList);
        if (filesList.length > 0) {
          await handleSelectFile(filesList[0]);
        } else {
          setSelectedFile(null);
          setFileContent("");
        }
        if (!cancelled) {
          setLoadError("");
          setLoadedKey(`${repositoryId}:${refreshCount}`);
        }
      } catch (err: unknown) {
        if (cancelled) return;
        setFiles([]);
        setGraphData({ nodes: [], edges: [] });
        setChunks([]);
        setSelectedFile(null);
        setFileContent("");
        setLoadError(err instanceof Error ? err.message : "Failed to load repository files");
        setLoadedKey(`${repositoryId}:${refreshCount}`);
      }
    };
    void loadRepositoryData();
    return () => {
      cancelled = true;
    };
  }, [repositoryId, refreshCount, handleSelectFile]);

  const handleSearchRAG = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!repository || !searchQuery) return;
    try {
      const res = await api.searchKnowledge(repository.id, searchQuery, 5);
      setSearchResults(res);
    } catch (err) {
      console.error(err);
    }
  };

  if (!repository) {
    return (
      <div className="p-8 text-center text-slate-500 rounded-xl border border-border bg-surface">
        Please select a repository from the top header to inspect code and knowledge graphs.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Top Selector Bar */}
      <div className="flex items-center justify-between pb-2 border-b border-border">
        <div>
          <h2 className="text-xl font-bold text-white tracking-tight">Repository Code & Knowledge Base</h2>
          <p className="text-xs text-slate-400 mt-0.5">
            AST-parsed symbol relationships, semantic RAG chunks, and interactive graph representation.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => {
              setLoadError("");
              setRefreshCount((count) => count + 1);
            }}
            disabled={loading}
            className="rounded-lg border border-border p-1.5 text-slate-400 transition-colors hover:bg-surface-raised hover:text-slate-200 disabled:cursor-not-allowed disabled:opacity-50"
            title="Refresh repository inventory"
            aria-label="Refresh repository inventory"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
          </button>
          <button
            onClick={() => setTab("code")}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
              tab === "code"
                ? "bg-primary-500/10 text-primary-300 border border-primary-500/30"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <FileCode className="w-3.5 h-3.5" />
            <span>Source Code</span>
          </button>
          <button
            onClick={() => setTab("graph")}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
              tab === "graph"
                ? "bg-primary-500/10 text-primary-300 border border-primary-500/30"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <Network className="w-3.5 h-3.5" />
            <span>Knowledge Graph</span>
          </button>
          <button
            onClick={() => setTab("rag")}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
              tab === "rag"
                ? "bg-primary-500/10 text-primary-300 border border-primary-500/30"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <Database className="w-3.5 h-3.5" />
            <span>RAG Chunks</span>
          </button>
        </div>
      </div>

      {tab === "code" && (
        <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
          {/* File Tree List */}
          <div className="rounded-xl border border-border bg-surface p-4 flex flex-col h-[600px]">
            <div className="flex items-center justify-between pb-3 border-b border-border text-xs font-semibold text-slate-300">
              <span>Files Inventory ({loading ? "Loading..." : files.length})</span>
              <span className="text-[10px] text-slate-500 font-mono">AST Parsed</span>
            </div>

            <div className="mt-3 overflow-y-auto space-y-1 flex-1 pr-1">
              {loadError && !loading && (
                <p className="px-2.5 py-2 text-xs text-rose-300">
                  Could not load repository files: {loadError}
                </p>
              )}
              {!loading && !loadError && visibleFiles.length === 0 && (
                <p className="px-2.5 py-2 text-xs text-slate-500">
                  No indexed files yet. Run the analysis pipeline, then refresh.
                </p>
              )}
              {visibleFiles.map((f) => {
                const isSelected = visibleSelectedFile?.id === f.id;
                return (
                  <button
                    key={f.id}
                    onClick={() => handleSelectFile(f)}
                    className={`w-full text-left px-2.5 py-1.5 rounded-md text-xs font-mono transition-all flex items-center justify-between ${
                      isSelected
                        ? "bg-primary-500/15 text-primary-300 font-semibold border border-primary-500/40"
                        : "text-slate-400 hover:text-slate-200 hover:bg-surface-raised"
                    }`}
                  >
                    <span className="truncate">{f.relative_path}</span>
                    <span className="text-[10px] text-slate-500 shrink-0 ml-2">{f.line_count}L</span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Code Viewer Panel */}
          <div className="lg:col-span-3 space-y-3">
            {visibleSelectedFile && (
              <div className="p-3 rounded-lg bg-surface border border-border flex items-center justify-between text-xs">
                <div>
                  <span className="font-mono text-white font-semibold">{visibleSelectedFile.relative_path}</span>
                  <span className="text-slate-500 ml-3">
                    {visibleSelectedFile.language} • {visibleSelectedFile.line_count} lines • {visibleSelectedFile.size_bytes} bytes
                  </span>
                </div>
                {visibleSelectedFile.is_test_file && (
                  <span className="px-2 py-0.5 rounded bg-amber-950 border border-amber-500/30 text-amber-300 text-[10px] font-mono">
                    Test File
                  </span>
                )}
              </div>
            )}

            <CodeViewer
              code={visibleSelectedFile ? fileContent : ""}
              language={visibleSelectedFile?.language.toLowerCase() || "python"}
              maxHeight="540px"
            />
          </div>
        </div>
      )}

      {tab === "graph" && (
        <KnowledgeGraphView nodes={visibleGraphData.nodes} edges={visibleGraphData.edges} />
      )}

      {tab === "rag" && (
        <div className="space-y-4">
          {/* Semantic Search Box */}
          <form onSubmit={handleSearchRAG} className="flex gap-2">
            <div className="relative flex-1">
              <Search className="w-4 h-4 text-slate-500 absolute left-3 top-3" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Query semantic knowledge base (e.g., 'discount ceiling rules', 'cart calculation')..."
                className="w-full bg-surface border border-border rounded-lg pl-9 pr-4 py-2 text-xs text-slate-200 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <button
              type="submit"
              className="px-4 py-2 rounded-lg bg-primary-500 hover:bg-primary-400 text-slate-950 text-xs font-semibold"
            >
              Search Embeddings
            </button>
          </form>

          {/* Search Results if any */}
          {searchResults.length > 0 && (
            <div className="space-y-3">
              <h3 className="text-xs font-semibold text-primary-400 uppercase tracking-wider font-mono">
                Semantic Matches ({searchResults.length})
              </h3>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {searchResults.map((r, i) => (
                  <div key={i} className="p-3.5 rounded-lg border border-border bg-surface">
                    <div className="flex items-center justify-between text-xs mb-2">
                      <span className="font-mono text-cyan-300 font-semibold">{r.file_path}</span>
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-cyan-950 text-cyan-400 font-mono">
                        Score: {r.similarity_score}
                      </span>
                    </div>
                    <pre className="text-[11px] font-mono text-slate-300 bg-[#05080f] p-2.5 rounded border border-border overflow-x-auto max-h-40">
                      {r.content}
                    </pre>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* All Chunks Grid */}
          <div className="space-y-2">
            <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider font-mono">
              Indexed Code Chunks ({visibleChunks.length})
            </h3>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {visibleChunks.slice(0, 10).map((chunk) => (
                <div key={chunk.id} className="p-3.5 rounded-lg border border-border bg-surface">
                  <div className="flex items-center justify-between text-xs mb-2">
                    <span className="font-mono text-slate-300">
                      {chunk.file_path} (L{chunk.start_line}-{chunk.end_line})
                    </span>
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 font-mono">
                      {chunk.chunk_type}
                    </span>
                  </div>
                  <pre className="text-[11px] font-mono text-slate-300 bg-[#05080f] p-2.5 rounded border border-border overflow-x-auto max-h-36">
                    {chunk.content}
                  </pre>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
