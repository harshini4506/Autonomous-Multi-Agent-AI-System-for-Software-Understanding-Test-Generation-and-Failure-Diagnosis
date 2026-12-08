import React from "react";

interface StatusBadgeProps {
  status: string;
  size?: "sm" | "md" | "lg";
}

export const StatusBadge: React.FC<StatusBadgeProps> = ({ status, size = "md" }) => {
  const s = (status || "UNKNOWN").toUpperCase();

  let colorClasses = "bg-slate-800 text-slate-300 border-slate-700";
  let dotColor = "bg-slate-400";

  if (["PASSED", "VERIFIED", "COMPLETED", "APPROVED"].includes(s)) {
    colorClasses = "bg-emerald-950/70 text-emerald-300 border-emerald-500/40 shadow-sm shadow-emerald-950";
    dotColor = "bg-emerald-400";
  } else if (["FAILED", "ERROR", "UNSUCCESSFUL", "REJECTED"].includes(s)) {
    colorClasses = "bg-rose-950/70 text-rose-300 border-rose-500/40 shadow-sm shadow-rose-950";
    dotColor = "bg-rose-400";
  } else if (["RUNNING", "ANALYZING", "PLANNING", "GENERATING", "EXECUTING", "DIAGNOSING", "REEXECUTING", "VERIFYING"].includes(s)) {
    colorClasses = "bg-cyan-950/70 text-cyan-300 border-cyan-500/40 animate-pulse";
    dotColor = "bg-cyan-400";
  } else if (["AWAITING_APPROVAL", "REPAIR_PROPOSED", "NEEDS_HUMAN_REVIEW"].includes(s)) {
    colorClasses = "bg-amber-950/70 text-amber-300 border-amber-500/40";
    dotColor = "bg-amber-400";
  } else if (["ANALYZED", "PLANNED", "GENERATED", "EXECUTED", "UPLOADED"].includes(s)) {
    colorClasses = "bg-indigo-950/70 text-indigo-300 border-indigo-500/40";
    dotColor = "bg-indigo-400";
  }

  const sizeClasses = {
    sm: "px-2 py-0.5 text-xs font-medium",
    md: "px-2.5 py-1 text-xs font-semibold",
    lg: "px-3 py-1.5 text-sm font-bold",
  }[size];

  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border ${colorClasses} ${sizeClasses}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${dotColor}`} />
      <span>{s.replace(/_/g, " ")}</span>
    </span>
  );
};
