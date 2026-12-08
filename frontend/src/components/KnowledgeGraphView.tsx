import React, { useState } from "react";
import { GraphNode, GraphEdge } from "../types/api";
import { Info, Box, Layers, PlayCircle, Globe } from "lucide-react";

interface KnowledgeGraphViewProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export const KnowledgeGraphView: React.FC<KnowledgeGraphViewProps> = ({ nodes, edges }) => {
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(nodes[0] || null);

  // Position nodes radially or in layered groups
  const width = 760;
  const height = 480;
  const centerX = width / 2;
  const centerY = height / 2;

  const nodePositions: Record<string, { x: number; y: number }> = {};
  nodes.forEach((node, idx) => {
    const angle = (idx / Math.max(1, nodes.length)) * 2 * Math.PI;
    const radius = 170 + (idx % 2 === 0 ? 30 : -20);
    nodePositions[node.id] = {
      x: centerX + radius * Math.cos(angle),
      y: centerY + radius * Math.sin(angle),
    };
  });

  const getNodeColor = (type: string) => {
    switch (type) {
      case "file":
      case "module":
        return "#3b82f6"; // Blue
      case "function":
        return "#06b6d4"; // Cyan
      case "class":
        return "#8b5cf6"; // Purple
      case "api":
        return "#10b981"; // Emerald
      case "test":
        return "#f59e0b"; // Amber
      default:
        return "#64748b";
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
      {/* SVG Canvas */}
      <div className="lg:col-span-3 rounded-xl border border-border bg-[#05080f] overflow-hidden relative shadow-inner">
        <div className="absolute top-3 left-3 z-10 flex gap-2">
          <span className="flex items-center gap-1.5 px-2 py-1 rounded bg-slate-900/80 border border-slate-700 text-xs text-slate-300">
            <span className="w-2.5 h-2.5 rounded-full bg-blue-500" /> Files
          </span>
          <span className="flex items-center gap-1.5 px-2 py-1 rounded bg-slate-900/80 border border-slate-700 text-xs text-slate-300">
            <span className="w-2.5 h-2.5 rounded-full bg-cyan-500" /> Functions
          </span>
          <span className="flex items-center gap-1.5 px-2 py-1 rounded bg-slate-900/80 border border-slate-700 text-xs text-slate-300">
            <span className="w-2.5 h-2.5 rounded-full bg-emerald-500" /> APIs
          </span>
          <span className="flex items-center gap-1.5 px-2 py-1 rounded bg-slate-900/80 border border-slate-700 text-xs text-slate-300">
            <span className="w-2.5 h-2.5 rounded-full bg-amber-500" /> Tests
          </span>
        </div>

        <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-[450px] select-none">
          <defs>
            <marker
              id="arrowhead"
              markerWidth="8"
              markerHeight="6"
              refX="14"
              refY="3"
              orient="auto"
            >
              <polygon points="0 0, 8 3, 0 6" fill="#334155" />
            </marker>
          </defs>

          {/* Edges */}
          {edges.map((edge, idx) => {
            const src = nodePositions[edge.source];
            const dst = nodePositions[edge.target];
            if (!src || !dst) return null;
            return (
              <g key={idx}>
                <line
                  x1={src.x}
                  y1={src.y}
                  x2={dst.x}
                  y2={dst.y}
                  stroke="#1e293b"
                  strokeWidth="1.5"
                  strokeDasharray={edge.relation === "calls" ? "4 2" : undefined}
                  markerEnd="url(#arrowhead)"
                />
              </g>
            );
          })}

          {/* Nodes */}
          {nodes.map((node) => {
            const pos = nodePositions[node.id] || { x: centerX, y: centerY };
            const isSelected = selectedNode?.id === node.id;
            const color = getNodeColor(node.type);

            return (
              <g
                key={node.id}
                transform={`translate(${pos.x}, ${pos.y})`}
                onClick={() => setSelectedNode(node)}
                className="cursor-pointer group"
              >
                <circle
                  r={isSelected ? 18 : 14}
                  fill={color}
                  fillOpacity={0.25}
                  stroke={color}
                  strokeWidth={isSelected ? 3 : 1.5}
                  className="transition-all duration-200 group-hover:scale-110"
                />
                <circle r={isSelected ? 6 : 4} fill={color} />
                <text
                  dy={25}
                  textAnchor="middle"
                  fill="#94a3b8"
                  fontSize="10"
                  fontFamily="monospace"
                  className="pointer-events-none select-none group-hover:fill-white font-medium"
                >
                  {node.label.length > 18 ? node.label.substring(0, 15) + "..." : node.label}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {/* Node Details Inspector */}
      <div className="rounded-xl border border-border bg-surface p-4 flex flex-col justify-between">
        <div>
          <div className="flex items-center gap-2 pb-3 border-b border-border text-sm font-semibold text-slate-200">
            <Info className="w-4 h-4 text-primary-400" />
            <span>Entity Inspector</span>
          </div>

          {selectedNode ? (
            <div className="mt-4 space-y-3 text-xs">
              <div>
                <span className="text-slate-500 block uppercase font-mono tracking-wider">Entity ID</span>
                <span className="font-mono text-slate-200 break-all">{selectedNode.id}</span>
              </div>
              <div>
                <span className="text-slate-500 block uppercase font-mono tracking-wider">Type</span>
                <span className="inline-block mt-0.5 px-2 py-0.5 rounded bg-surface-raised border border-border text-primary-300 font-mono">
                  {selectedNode.type}
                </span>
              </div>
              <div>
                <span className="text-slate-500 block uppercase font-mono tracking-wider">Label</span>
                <span className="font-semibold text-slate-100">{selectedNode.label}</span>
              </div>

              {selectedNode.details && (
                <div>
                  <span className="text-slate-500 block uppercase font-mono tracking-wider mb-1">Attributes</span>
                  <div className="p-2 rounded bg-[#05080f] border border-border text-slate-400 font-mono space-y-1">
                    {Object.entries(selectedNode.details).map(([k, v]) => (
                      <div key={k} className="flex justify-between">
                        <span className="text-slate-500">{k}:</span>
                        <span className="text-slate-300">{String(v)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div>
                <span className="text-slate-500 block uppercase font-mono tracking-wider mb-1">
                  Connected Relationships
                </span>
                <div className="space-y-1 text-slate-300">
                  {edges
                    .filter((e) => e.source === selectedNode.id || e.target === selectedNode.id)
                    .map((e, idx) => (
                      <div key={idx} className="p-1.5 rounded bg-surface-raised border border-border flex items-center justify-between text-[11px]">
                        <span className="text-primary-400">{e.relation}</span>
                        <span className="text-slate-400 truncate max-w-[130px]">
                          {e.source === selectedNode.id ? `-> ${e.target.split(":")[-1]}` : `<- ${e.source.split(":")[-1]}`}
                        </span>
                      </div>
                    ))}
                </div>
              </div>
            </div>
          ) : (
            <p className="mt-4 text-xs text-slate-500">Click a node on the graph to inspect relationships and attributes.</p>
          )}
        </div>

        <div className="pt-3 border-t border-border text-[11px] text-slate-500">
          Total Nodes: {nodes.length} | Edges: {edges.length}
        </div>
      </div>
    </div>
  );
};
