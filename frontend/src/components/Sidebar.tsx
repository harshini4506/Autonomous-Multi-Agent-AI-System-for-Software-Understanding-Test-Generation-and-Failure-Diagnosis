import React from "react";
import {
  LayoutDashboard, FolderGit2, Code2, FileSpreadsheet,
  FlaskConical, PlayCircle, Stethoscope, ShieldCheck,
  BarChart3, Settings as SettingsIcon
} from "lucide-react";

export type TabKey =
  | "dashboard"
  | "repos"
  | "explorer"
  | "planning"
  | "generation"
  | "execution"
  | "diagnosis"
  | "repair"
  | "research"
  | "settings";

interface SidebarProps {
  currentTab: TabKey;
  onSelectTab: (tab: TabKey) => void;
}

export const Sidebar: React.FC<SidebarProps> = ({ currentTab, onSelectTab }) => {
  const navItems: Array<{ key: TabKey; label: string; icon: React.ReactNode; badge?: string }> = [
    { key: "dashboard", label: "Dashboard", icon: <LayoutDashboard className="w-4 h-4" /> },
    { key: "repos", label: "Repositories", icon: <FolderGit2 className="w-4 h-4" /> },
    { key: "explorer", label: "Code & Graph", icon: <Code2 className="w-4 h-4" /> },
    { key: "planning", label: "AI Planning", icon: <FileSpreadsheet className="w-4 h-4" /> },
    { key: "generation", label: "Test Generation", icon: <FlaskConical className="w-4 h-4" /> },
    { key: "execution", label: "Execution Center", icon: <PlayCircle className="w-4 h-4" /> },
    { key: "diagnosis", label: "Failure Diagnosis", icon: <Stethoscope className="w-4 h-4" /> },
    { key: "repair", label: "Repair & Self-Healing", icon: <ShieldCheck className="w-4 h-4" />, badge: "Heal" },
    { key: "research", label: "Evaluation & Research", icon: <BarChart3 className="w-4 h-4" />, badge: "A-E" },
    { key: "settings", label: "Settings", icon: <SettingsIcon className="w-4 h-4" /> },
  ];

  return (
    <aside className="w-64 border-r border-border bg-surface flex flex-col justify-between shrink-0 select-none">
      <div className="p-3 space-y-1">
        <div className="px-3 py-2 text-[10px] font-mono uppercase tracking-wider text-slate-500">
          Navigation Modules
        </div>

        {navItems.map((item) => {
          const isActive = currentTab === item.key;
          return (
            <button
              key={item.key}
              onClick={() => onSelectTab(item.key)}
              className={`w-full flex items-center justify-between px-3 py-2.5 rounded-lg text-xs font-medium transition-all ${
                isActive
                  ? "bg-primary-500/10 text-primary-300 border border-primary-500/30 shadow-sm"
                  : "text-slate-400 hover:text-slate-200 hover:bg-surface-raised"
              }`}
            >
              <div className="flex items-center gap-3">
                <span className={isActive ? "text-primary-400" : "text-slate-400"}>
                  {item.icon}
                </span>
                <span>{item.label}</span>
              </div>
              {item.badge && (
                <span className="text-[10px] px-1.5 py-0.5 rounded bg-accent-950 border border-accent-500/30 text-accent-400 font-mono">
                  {item.badge}
                </span>
              )}
            </button>
          );
        })}
      </div>

      <div className="p-4 border-t border-border text-[11px] text-slate-500 space-y-2">
        <div className="flex items-center justify-between">
          <span>Agent Protocol:</span>
          <span className="text-primary-400 font-mono">v1.0-research</span>
        </div>
        <div className="flex items-center justify-between">
          <span>Architecture:</span>
          <span className="text-slate-300 font-mono">7-Agent Mesh</span>
        </div>
      </div>
    </aside>
  );
};
