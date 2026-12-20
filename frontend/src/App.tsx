import React, { useState, useEffect } from "react";
import { Repository, TestExecution, TestCase } from "./types/api";
import { api } from "./services/api";
import { Header } from "./components/Header";
import { Sidebar, TabKey } from "./components/Sidebar";
import { DashboardPage } from "./pages/DashboardPage";
import { ReposPage } from "./pages/ReposPage";
import { ExplorerPage } from "./pages/ExplorerPage";
import { PlanningPage } from "./pages/PlanningPage";
import { GenerationPage } from "./pages/GenerationPage";
import { ExecutionPage } from "./pages/ExecutionPage";
import { DiagnosisPage } from "./pages/DiagnosisPage";
import { RepairPage } from "./pages/RepairPage";
import { ResearchPage } from "./pages/ResearchPage";
import { SettingsPage } from "./pages/SettingsPage";

export const App: React.FC = () => {
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [selectedRepo, setSelectedRepo] = useState<Repository | null>(null);
  const [currentTab, setCurrentTab] = useState<TabKey>("dashboard");
  const [executions, setExecutions] = useState<TestExecution[]>([]);
  const [tests, setTests] = useState<TestCase[]>([]);
  const [serverHealthy, setServerHealthy] = useState(false);
  const [isRunningPipeline, setIsRunningPipeline] = useState(false);

  useEffect(() => {
    checkHealth();
    loadRepositories();
    const interval = setInterval(() => {
      checkHealth();
    }, 15000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    if (selectedRepo) {
      loadRepoTelemetry(selectedRepo.id);
    }
  }, [selectedRepo]);

  const checkHealth = async () => {
    try {
      await api.getHealth();
      setServerHealthy(true);
    } catch {
      setServerHealthy(false);
    }
  };

  const loadRepositories = async () => {
    try {
      const list = await api.getRepositories();
      setRepositories(list);
      if (!selectedRepo || !list.some((repo) => repo.id === selectedRepo.id)) {
        setSelectedRepo(list[0] || null);
      }
    } catch (err) {
      console.error(err);
    }
  };

  const loadRepoTelemetry = async (repoId: string) => {
    try {
      const [execList, testList] = await Promise.all([
        api.getExecutions(repoId).catch(() => []),
        api.getTests(repoId).catch(() => []),
      ]);
      setExecutions(execList);
      setTests(testList);
    } catch (err) {
      console.error(err);
    }
  };

  const handleRunFullPipeline = async () => {
    if (!selectedRepo) return;
    setIsRunningPipeline(true);
    try {
      const res = await api.runFullPipeline(selectedRepo.id);
      if (res.status === "FAILED") {
        throw new Error(res.error || "The autonomous pipeline failed");
      }
      if (res.status === "NEEDS_HUMAN_REVIEW") {
        alert(
          res.repair_blocked_reason ||
            "The pipeline needs human review before it can safely repair this failure.",
        );
      }
      await loadRepositories();
      await loadRepoTelemetry(selectedRepo.id);
      // Show the repair proposal for review, or return to the dashboard if none was created.
      if (res.stages_completed?.includes("REPAIR")) {
        setCurrentTab("repair");
      } else {
        setCurrentTab("dashboard");
      }
    } catch (err: any) {
      alert(`Pipeline error: ${err.message}`);
    } finally {
      setIsRunningPipeline(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-background text-slate-100 font-sans selection:bg-primary-500/30 selection:text-primary-300">
      <Header
        repositories={repositories}
        selectedRepo={selectedRepo}
        onSelectRepo={(r) => setSelectedRepo(r)}
        onRunPipeline={handleRunFullPipeline}
        isRunningPipeline={isRunningPipeline}
        serverHealthy={serverHealthy}
        onRefresh={() => {
          loadRepositories();
          if (selectedRepo) loadRepoTelemetry(selectedRepo.id);
        }}
      />

      <div className="flex flex-1 overflow-hidden">
        <Sidebar currentTab={currentTab} onSelectTab={(t) => setCurrentTab(t)} />

        <main className="flex-1 overflow-y-auto p-6 bg-[#080c14]/50">
          <div className="max-w-7xl mx-auto">
            {currentTab === "dashboard" && (
              <DashboardPage
                repositories={repositories}
                selectedRepo={selectedRepo}
                executions={executions}
                tests={tests}
                onNavigate={(t) => setCurrentTab(t)}
                onRunPipeline={handleRunFullPipeline}
              />
            )}

            {currentTab === "repos" && (
              <ReposPage
                repositories={repositories}
                selectedRepo={selectedRepo}
                onSelectRepo={(r) => setSelectedRepo(r)}
                onRefresh={loadRepositories}
              />
            )}

            {currentTab === "explorer" && (
              <ExplorerPage repository={selectedRepo} />
            )}

            {currentTab === "planning" && (
              <PlanningPage
                repository={selectedRepo}
                onNavigateToGen={() => setCurrentTab("generation")}
              />
            )}

            {currentTab === "generation" && (
              <GenerationPage
                repository={selectedRepo}
                onNavigateToExec={() => setCurrentTab("execution")}
              />
            )}

            {currentTab === "execution" && (
              <ExecutionPage
                repository={selectedRepo}
                onNavigateToDiag={() => setCurrentTab("diagnosis")}
              />
            )}

            {currentTab === "diagnosis" && (
              <DiagnosisPage
                repository={selectedRepo}
                onNavigateToRepair={() => setCurrentTab("repair")}
              />
            )}

            {currentTab === "repair" && (
              <RepairPage repository={selectedRepo} />
            )}

            {currentTab === "research" && (
              <ResearchPage repository={selectedRepo} />
            )}

            {currentTab === "settings" && (
              <SettingsPage />
            )}
          </div>
        </main>
      </div>
    </div>
  );
};

export default App;
