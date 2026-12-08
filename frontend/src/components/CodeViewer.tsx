import React, { useState } from "react";
import { Copy, Check } from "lucide-react";

interface CodeViewerProps {
  code: string;
  language?: string;
  maxHeight?: string;
  showLineNumbers?: boolean;
}

export const CodeViewer: React.FC<CodeViewerProps> = ({
  code,
  language = "python",
  maxHeight = "500px",
  showLineNumbers = true,
}) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const lines = (code || "").split("\n");

  return (
    <div className="relative rounded-lg border border-border bg-[#05080f] overflow-hidden text-sm">
      <div className="flex items-center justify-between px-4 py-2 bg-surface border-b border-border text-xs text-slate-400">
        <span className="font-mono uppercase text-primary-400">{language}</span>
        <button
          onClick={handleCopy}
          className="flex items-center gap-1.5 px-2 py-1 rounded bg-surface-raised hover:bg-slate-700 text-slate-300 transition-colors"
          title="Copy code"
        >
          {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
          <span>{copied ? "Copied" : "Copy"}</span>
        </button>
      </div>

      <div
        className="overflow-auto font-mono p-4 text-slate-200"
        style={{ maxHeight }}
      >
        <table className="w-full border-collapse">
          <tbody>
            {lines.map((line, idx) => (
              <tr key={idx} className="hover:bg-slate-800/40">
                {showLineNumbers && (
                  <td className="w-10 pr-4 text-right select-none text-slate-600 text-xs align-top">
                    {idx + 1}
                  </td>
                )}
                <td className="whitespace-pre font-mono text-xs leading-relaxed">
                  {line || " "}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
