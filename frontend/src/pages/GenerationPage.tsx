import React, { useState, useEffect } from "react";
import { Repository, TestCase, TestPlan } from "../types/api";
import { api } from "../services/api";
import { CodeViewer } from "../components/CodeViewer";
import {
  FlaskConical, CheckCircle2, AlertCircle, Sparkles,
  RefreshCw
} from "lucide-react";

interface GenerationPageProps {
  repository: Repository | null;
  onNavigateToExec?: () => void;
}

export const GenerationPage: React.FC<GenerationPageProps> = ({ repository, onNavigateToExec }) => {
  const [tests, setTests] = useState<TestCase[]>([]);
  const [plan, setPlan] = useState<TestPlan | null>(null);
  const [selectedTestId, setSelectedTestId] = useState<string | null>(null);
  const [loadedRepositoryId, setLoadedRepositoryId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<{ repositoryId: string; message: string } | null>(null);
  const [planLoadError, setPlanLoadError] = useState("");

  useEffect(() => {
    const repositoryId = repository?.id;
    if (!repositoryId) {
      return;
    }

    let cancelled = false;
    Promise.allSettled([
      api.getTests(repositoryId),
      api.getTestPlan(repositoryId),
    ]).then(([testsResult, planResult]) => {
        if (cancelled) return;
        setLoadedRepositoryId(repositoryId);
        if (testsResult.status === "fulfilled") {
          setTests(testsResult.value);
          setSelectedTestId(testsResult.value[0]?.id ?? null);
          setLoadError(null);
        } else {
          setTests([]);
          setSelectedTestId(null);
          setLoadError({
            repositoryId,
            message: testsResult.reason instanceof Error
              ? testsResult.reason.message
              : "Unable to load generated tests.",
          });
        }
        if (planResult.status === "fulfilled") {
          setPlan(planResult.value);
          setPlanLoadError("");
        } else {
          setPlan(null);
          setPlanLoadError(
            planResult.reason instanceof Error
              ? planResult.reason.message
              : "Unable to load planned scenarios.",
          );
        }
      });

    return () => {
      cancelled = true;
    };
  }, [repository?.id]);

  const visibleTests = loadedRepositoryId === repository?.id ? tests : [];
  const visiblePlan = loadedRepositoryId === repository?.id ? plan : null;
  const selectedTest =
    visibleTests.find((testCase) => testCase.id === selectedTestId) ?? visibleTests[0] ?? null;
  const categoryLabel = (category: string) =>
    category === "functional" ? "positive" :
    category === "api" ? "positive / API" : category;
  const generatedTestCases = visibleTests.filter((testCase) =>
    testCase.file_path.replace(/\\/g, "/").startsWith("tests/generated/"),
  );
  const repositoryTestCases = visibleTests.length - generatedTestCases.length;
  const readyGeneratedTestCount = generatedTestCases.filter(
    (testCase) => testCase.syntax_valid && Boolean(testCase.generated_code.trim()),
  ).length;
  const scenarioCounts = (visiblePlan?.scenarios ?? []).reduce<Record<string, number>>(
    (counts, scenario) => {
      counts[scenario.category] = (counts[scenario.category] ?? 0) + 1;
      return counts;
    },
    {},
  );

  const handleGenerateTests = async () => {
    if (!repository) return;
    setLoading(true);
    try {
      const generated = await api.generateTests(repository.id);
      setTests(generated);
      setLoadedRepositoryId(repository.id);
      setSelectedTestId(generated[0]?.id ?? null);
      setLoadError(null);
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
      setTests((current) =>
        current.map((test) => (test.id === updated.id ? updated : test))
      );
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
      {loadError?.repositoryId === repository.id && (
        <div role="alert" className="rounded-lg border border-red-500/30 bg-red-950/30 p-3 text-xs text-red-300">
          Could not load generated tests: {loadError.message}
        </div>
      )}
      {planLoadError && loadedRepositoryId === repository.id && (
        <div role="alert" className="rounded-lg border border-amber-500/30 bg-amber-950/20 p-3 text-xs text-amber-200">
          Could not load planned scenarios: {planLoadError}
        </div>
      )}

      {/* Top Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-border">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className="text-xs font-mono uppercase tracking-wider text-primary-400">Agent 3: Test Generation</span>
            <span className="text-slate-500">•</span>
            <span className="text-xs text-slate-400">
              {readyGeneratedTestCount} generated • {repositoryTestCases} existing repository tests
            </span>
          </div>
          <h2 className="text-xl font-bold text-white tracking-tight">Executable Test Generation</h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Generates tests from verifiable repository contracts; all existing repository tests can still be run automatically.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={handleGenerateTests}
            disabled={loading}
            className="flex items-center gap-2 px-3.5 py-2 rounded-lg bg-primary-500 hover:bg-primary-400 text-slate-950 font-semibold text-xs shadow-md shadow-cyan-950 transition-all disabled:opacity-50"
          >
            {loading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
            <span>{visibleTests.length > 0 ? "Regenerate Test Suite" : "Generate Tests"}</span>
          </button>
          {onNavigateToExec && visibleTests.length > 0 && (
            <button
              onClick={onNavigateToExec}
              className="rounded-lg border border-border px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-surface-raised"
            >
              View execution results
            </button>
          )}
        </div>
      </div>

      {visiblePlan && visiblePlan.scenarios.length > 0 && (
        <section className="rounded-xl border border-border bg-surface p-4">
          <div className="flex items-center justify-between gap-4 border-b border-border pb-3">
            <div>
              <h3 className="text-sm font-bold text-white">Planned Test Scenarios</h3>
              <p className="mt-1 text-xs text-slate-400">
                {visiblePlan.scenarios.length} evidence-based scenarios; not every possible input combination.
                Scenarios without a verifiable contract are listed but are not run as fabricated assertions.
              </p>
              <div className="mt-2 flex flex-wrap gap-2">
                {Object.entries(scenarioCounts).map(([category, count]) => (
                  <span
                    key={category}
                    className="rounded border border-border bg-[#05080f] px-2 py-1 text-[10px] font-mono text-slate-300"
                  >
                    {categoryLabel(category)}: {count}
                  </span>
                ))}
              </div>
            </div>
            <span className="text-xs font-mono text-slate-400">
              {visiblePlan.scenarios.length} total
            </span>
          </div>
          <div className="mt-3 grid grid-cols-1 xl:grid-cols-2 gap-3">
            {visiblePlan.scenarios.map((scenario) => {
              const testPath = `tests/generated/test_${scenario.id.toLowerCase().replace(/-/g, "_")}.py`;
              const executableCase = visibleTests.find((testCase) => testCase.file_path === testPath);
              return (
                <article key={scenario.id} className="rounded-lg border border-border bg-[#05080f] p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-[10px] uppercase font-mono px-2 py-0.5 rounded bg-cyan-950 text-cyan-300 border border-cyan-500/30">
                      {categoryLabel(scenario.category)}
                    </span>
                    <span className={`text-[10px] font-mono ${
                      executableCase?.syntax_valid ? "text-emerald-300" : "text-amber-300"
                    }`}>
                      {executableCase?.syntax_valid
                        ? "Executable test generated"
                        : "Scenario only — no verified assertion"}
                    </span>
                  </div>
                  <h4 className="mt-2 text-xs font-semibold text-slate-100">{scenario.title}</h4>
                  <p className="mt-1 text-xs text-slate-300">{scenario.description}</p>
                  <dl className="mt-3 space-y-1.5 text-[11px]">
                    <div><dt className="inline text-slate-500">Target: </dt><dd className="inline text-slate-300">{scenario.target_functionality} ({scenario.target_file})</dd></div>
                    <div><dt className="inline text-slate-500">Preconditions: </dt><dd className="inline text-slate-300">{scenario.preconditions}</dd></div>
                    <div><dt className="inline text-slate-500">Expected: </dt><dd className="inline text-emerald-300/90">{scenario.expected_outcome}</dd></div>
                  </dl>
                </article>
              );
            })}
          </div>
        </section>
      )}

      {visibleTests.length > 0 ? (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Test Case Selection Drawer */}
          <div className="rounded-xl border border-border bg-surface p-4 flex flex-col h-[600px]">
            <div className="flex items-center justify-between pb-3 border-b border-border text-xs font-semibold text-slate-300">
              <span>Executable Test Cases ({visibleTests.length})</span>
              <span className="text-[10px] text-slate-400 font-mono">
                {readyGeneratedTestCount} generated / {repositoryTestCases} existing
              </span>
            </div>

            <div className="mt-3 overflow-y-auto space-y-2 flex-1 pr-1">
              {visibleTests.map((tc) => {
                const isSelected = selectedTest?.id === tc.id;
                const isSourceTest = tc.source_references.some(
                  (reference) => reference.origin === "repository_test",
                );
                return (
                  <div
                    key={tc.id}
                    onClick={() => setSelectedTestId(tc.id)}
                    className={`p-3 rounded-lg border transition-all cursor-pointer ${
                      isSelected
                        ? "bg-surface-raised border-primary-500/50 shadow-sm"
                        : "bg-[#05080f] hover:bg-surface-raised border-border"
                    }`}
                  >
                    <div className="flex items-center justify-between mb-1.5">
                      <span className="text-[10px] uppercase font-mono px-2 py-0.5 rounded bg-cyan-950 text-cyan-300 border border-cyan-500/30">
                        {categoryLabel(tc.category)}
                      </span>
                      <span className={`text-[10px] font-mono flex items-center gap-1 ${
                        tc.syntax_valid ? "text-emerald-400" : "text-amber-400"
                      }`}>
                        {tc.syntax_valid
                          ? <CheckCircle2 className="w-3 h-3" />
                          : <AlertCircle className="w-3 h-3" />}
                        {tc.syntax_valid && tc.generated_code
                          ? isSourceTest ? "Existing test" : "Ready"
                          : tc.generated_code
                            ? "Invalid source"
                            : "No contract"}
                      </span>
                    </div>

                    <h4 className="text-xs font-mono font-bold text-slate-200 truncate">{tc.name}</h4>
                    <p className="text-[11px] text-slate-400 mt-1 line-clamp-1">{tc.target_functionality}</p>

                    <div className="mt-2.5 pt-2 border-t border-border flex items-center justify-between text-[11px]">
                      <span className="text-slate-500 font-mono truncate max-w-[150px]">{tc.file_path}</span>
                      {isSourceTest ? (
                        <span className="text-[10px] text-cyan-300 font-mono">In repository</span>
                      ) : (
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
                      )}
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
                      {categoryLabel(selectedTest.category)}
                    </span>
                  </div>
                  <span className="text-xs text-slate-400 font-mono">{selectedTest.file_path}</span>
                </div>

                <div className="grid grid-cols-2 gap-2 text-xs font-mono bg-[#05080f] p-2.5 rounded border border-border mt-3 text-slate-400">
                  {selectedTest.source_references.some(
                    (reference) => reference.origin === "repository_test",
                  ) && (
                    <div className="col-span-2 text-cyan-300">
                      Existing repository test
                    </div>
                  )}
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

            {selectedTest?.generated_code ? (
              <>
                {selectedTest.source_references.some(
                  (reference) => reference.origin === "repository_test",
                ) && (
                  <p className="rounded-lg border border-cyan-500/20 bg-cyan-950/20 p-3 text-xs text-cyan-200">
                    This is an existing test from the repository. It is included in
                    automatic execution and is not rewritten by the generator.
                  </p>
                )}
                <CodeViewer
                  code={selectedTest.generated_code}
                  language="python"
                  maxHeight="480px"
                />
              </>
            ) : selectedTest ? (
              <div role="alert" className="rounded-xl border border-amber-500/30 bg-amber-950/20 p-5 text-sm text-amber-200">
                <h3 className="font-semibold">Test source was not generated</h3>
                <p className="mt-2 text-xs text-amber-100/80">
                  {selectedTest.syntax_error || "No generated source is available for this test case."}
                </p>
                <p className="mt-2 text-xs text-slate-400">
                  This scenario cannot become a reliable assertion from available project evidence. Existing repository tests are still run automatically and their individual results appear in Execution.
                </p>
              </div>
            ) : (
              <CodeViewer
                code="# Select a test case to view source code"
                language="python"
                maxHeight="480px"
              />
            )}
          </div>
        </div>
      ) : (
        <div className="rounded-xl border border-dashed border-border p-12 text-center bg-surface/50">
          <FlaskConical className="w-10 h-10 text-slate-600 mx-auto mb-3" />
          <h3 className="text-sm font-semibold text-slate-300">No Generated Tests Found</h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto mt-1 mb-4">
            The agent only adds tests when project evidence supports a concrete expected result. Existing tests remain available in the Execution step.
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
