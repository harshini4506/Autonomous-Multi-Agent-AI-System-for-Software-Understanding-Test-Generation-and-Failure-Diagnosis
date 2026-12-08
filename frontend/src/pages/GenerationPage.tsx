import React, { useState, useEffect } from "react";
import { Repository, TestCase } from "../types/api";
import { api } from "../services/api";
import { CodeViewer } from "../components/CodeViewer";
import {
  FlaskConical, CheckCircle2, AlertCircle, Sparkles,
  FileCode, Play, Eye, Check, RefreshCw
} from "lucide-react";

interface GenerationPageProps {
  repository: Repository | null;
  onNavigateToExec?: () => void;
}

export const GenerationPage: React.FC<GenerationPageProps> = ({ repository, onNavigateToExec }) => {
  const [tests, setTests] = useState<TestCase[]>([]);
  const [selectedTest, setSelectedTest] = useState<TestCase | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (repository) {
      loadTests();
    }
  }, [repository]);

  const loadTests = async () => {
    if (!repository) return;
    try {
      const list = await api.getTests(repository.id);
      setTests(list);
      if (list.length > 0 && !selectedTest) {
        setSelectedTest(list[0]);
      }
    } catch {
      setTests([]);
    }
  };

  const handleGenerateTests = async () => {
    if (!repository) return;
    setLoading(true);
    try {
      const generated = await api.generateTests(repository.id);
      setTests(generated);
      if (generated.length > 0) setSelectedTest(generated[0]);
    } catch (err: any) {
      alert(`Generation failed: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const handleToggleApproval = async (testCase: TestCase) => {
    if (!repository) return;
    try {
      const updated = await api.approveTestCase(repository.id, testCase.id, !testCase.is_approved);
      setTests(tests.map((t) => (t.id === updated.id ? updated : t)));
      if (selectedTest?.id === updated.id) setSelectedTest(updated);
    } catch (err: any) {
      alert(`Approval error: ${err.message}`);
    }
  };

  if (!repository) {
    return (
      <div className="p-8 text-center text-slate-500 rounded-xl border border-border bg-surface">
        Please select a repository to generate or view test suites.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-border">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className="text-xs font-mono uppercase tracking-wider text-primary-400">Agent 3: Test Generation</span>
            <span className="text-slate-500">•</span>
            <span className="text-xs text-slate-400">AST Syntax Validated</span>
          </div>
          <h2 className="text-xl font-bold text-white tracking-tight">Executable Test Generation</h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Generates pytest and HTTPX test suites with rich assertions, fixtures, and AST syntax validation.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={handleGenerateTests}
            disabled={loading}
            className="flex items-center gap-2 px-3.5 py-2 rounded-lg bg-primary-500 hover:bg-primary-400 text-slate-950 font-semibold text-xs shadow-md shadow-cyan-950 transition-all disabled:opacity-50"
          >
            {loading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
            <span>{tests.length > 0 ? "Regenerate Test Suite" : "Generate Tests"}</span>
          </button>
        </div>
      </div>

      {tests.length > 0 ? (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Test Case Selection Drawer */}
          <div className="rounded-xl border border-border bg-surface p-4 flex flex-col h-[600px]">
            <div className="flex items-center justify-between pb-3 border-b border-border text-xs font-semibold text-slate-300">
              <span>Generated Suites ({tests.length})</span>
              <span className="text-[10px] text-emerald-400 font-mono">100% Valid AST</span>
            </div>

            <div className="mt-3 overflow-y-auto space-y-2 flex-1 pr-1">
              {tests.map((tc) => {
                const isSelected = selectedTest?.id === tc.id;
                return (
                  <div
                    key={tc.id}
                    onClick={() => setSelectedTest(tc)}
                    className={`p-3 rounded-lg border transition-all cursor-pointer ${
                      isSelected
                        ? "bg-surface-raised border-primary-500/50 shadow-sm"
                        : "bg-[#05080f] hover:bg-surface-raised border-border"
                    }`}
                  >
                    <div className="flex items-center justify-between mb-1.5">
                      <span className="text-[10px] uppercase font-mono px-2 py-0.5 rounded bg-cyan-950 text-cyan-300 border border-cyan-500/30">
                        {tc.category}
                      </span>
                      <span className="text-[10px] font-mono text-emerald-400 flex items-center gap-1">
                        <CheckCircle2 className="w-3 h-3" /> Valid AST
                      </span>
                    </div>

                    <h4 className="text-xs font-mono font-bold text-slate-200 truncate">{tc.name}</h4>
                    <p className="text-[11px] text-slate-400 mt-1 line-clamp-1">{tc.target_functionality}</p>

                    <div className="mt-2.5 pt-2 border-t border-border flex items-center justify-between text-[11px]">
                      <span className="text-slate-500 font-mono truncate max-w-[150px]">{tc.file_path}</span>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          handleToggleApproval(tc);
                        }}
                        className={`text-[10px] px-2 py-0.5 rounded font-mono ${
                          tc.is_approved
                            ? "bg-emerald-950/60 text-emerald-300 border border-emerald-500/30"
                            : "bg-slate-800 text-slate-400"
                        }`}
                      >
                        {tc.is_approved ? "Approved" : "Pending"}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Test Code Viewer Panel */}
          <div className="lg:col-span-2 space-y-3">
            {selectedTest && (
              <div className="p-4 rounded-xl border border-border bg-surface">
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center gap-2">
                    <h3 className="text-sm font-bold text-white font-mono">{selectedTest.name}</h3>
                    <span className="text-[10px] px-2 py-0.5 rounded bg-surface-raised border border-border text-primary-300 uppercase font-mono">
                      {selectedTest.category}
                    </span>
                  </div>
                  <span className="text-xs text-slate-400 font-mono">{selectedTest.file_path}</span>
                </div>

                <div className="grid grid-cols-2 gap-2 text-xs font-mono bg-[#05080f] p-2.5 rounded border border-border mt-3 text-slate-400">
                  <div>
                    <span className="text-slate-500">Target Functionality:</span> {selectedTest.target_functionality}
                  </div>
                  <div>
                    <span className="text-slate-500">Target File:</span> {selectedTest.target_file}
                  </div>
                  <div className="col-span-2 text-emerald-400/90">
                    <span className="text-slate-500">Expected Outcome:</span> {selectedTest.expected_outcome}
                  </div>
                </div>
              </div>
            )}

            <CodeViewer
              code={selectedTest?.generated_code || "# Select a test case to view source code"}
              language="python"
              maxHeight="480px"
            />
          </div>
        </div>
      ) : (
        <div className="rounded-xl border border-dashed border-border p-12 text-center bg-surface/50">
          <FlaskConical className="w-10 h-10 text-slate-600 mx-auto mb-3" />
          <h3 className="text-sm font-semibold text-slate-300">No Generated Tests Found</h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto mt-1 mb-4">
            The Test Generation Agent uses the approved AI Test Plan to synthesize executable pytest suites with strict AST syntax validation.
          </p>
          <button
            onClick={handleGenerateTests}
            disabled={loading}
            className="px-4 py-2 rounded-lg bg-primary-500 hover:bg-primary-400 text-slate-950 text-xs font-semibold shadow-md shadow-cyan-950"
          >
            {loading ? "Generating Pytest Suites..." : "Generate Test Suites"}
          </button>
        </div>
      )}
    </div>
  );
};
