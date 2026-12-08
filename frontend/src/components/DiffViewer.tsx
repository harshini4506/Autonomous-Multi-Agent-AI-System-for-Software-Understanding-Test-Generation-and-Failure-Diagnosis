import React from "react";

interface DiffViewerProps {
  diffText: string;
  maxHeight?: string;
}

export const DiffViewer: React.FC<DiffViewerProps> = ({ diffText, maxHeight = "400px" }) => {
  const lines = (diffText || "").split("\n");

  return (
    <div className="rounded-lg border border-border bg-[#05080f] overflow-hidden text-xs font-mono">
      <div className="px-4 py-2 bg-surface border-b border-border text-xs text-slate-400 flex items-center justify-between">
        <span className="font-semibold text-slate-300">Unified Diff Patch</span>
        <span className="text-slate-500">Green: Additions (+) | Red: Deletions (-)</span>
      </div>

      <div className="overflow-auto p-3" style={{ maxHeight }}>
        {lines.map((line, idx) => {
          let lineBg = "hover:bg-slate-800/30 text-slate-300";
          let badge = null;

          if (line.startsWith("+") && !line.startsWith("+++")) {
            lineBg = "bg-emerald-950/40 text-emerald-300 font-medium";
            badge = <span className="text-emerald-500 font-bold mr-2 select-none">+</span>;
          } else if (line.startsWith("-") && !line.startsWith("---")) {
            lineBg = "bg-rose-950/40 text-rose-300 font-medium";
            badge = <span className="text-rose-500 font-bold mr-2 select-none">-</span>;
          } else if (line.startsWith("@@")) {
            lineBg = "bg-cyan-950/30 text-cyan-400 italic py-0.5";
          } else if (line.startsWith("---") || line.startsWith("+++")) {
            lineBg = "text-slate-500 font-semibold";
          }

          return (
            <div key={idx} className={`px-2 py-0.5 whitespace-pre leading-relaxed ${lineBg}`}>
              {badge}
              {line}
            </div>
          );
        })}
      </div>
    </div>
  );
};
