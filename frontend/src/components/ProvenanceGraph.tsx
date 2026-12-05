"use client";

import "@xyflow/react/style.css";

import {
  Background,
  Controls,
  Handle,
  MarkerType,
  MiniMap,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import { Bot, FileText, GitBranch, Mail, ShieldAlert } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import type { GraphNode } from "@/lib/api";
import { derivedFactIds, isRevokedNode, layoutGraph, lineage } from "@/lib/graph";

import { useCockpit } from "./CockpitProvider";
import { Empty, EndpointNotice } from "./ui";

const COLORS = {
  verified: "#10b981",
  poisoned: "#f43f5e",
  rebuilt: "#f59e0b",
  derived: "#a78bfa",
  accent: "#38bdf8",
  border: "#1f2937",
  muted: "#64748b",
};

type MemNodeData = {
  node: GraphNode;
  derived: boolean;
  rebuilt: boolean;
  dimmed: boolean;
  selected: boolean;
};
type MemNode = Node<MemNodeData, "memory">;

function nodeColor(d: MemNodeData): string {
  const { node } = d;
  if (node.type === "source") {
    if (node.data.status === "blocked") return COLORS.poisoned;
    return node.data.status === "active" ? COLORS.verified : COLORS.poisoned;
  }
  if (node.type === "action") return node.data.flagged_by_rollback ? COLORS.rebuilt : COLORS.accent;
  if (node.data.status === "revoked") return COLORS.poisoned;
  if (d.rebuilt) return COLORS.rebuilt;
  return d.derived ? COLORS.derived : COLORS.verified;
}

function truncate(text: string, max = 46): string {
  return text.length > max ? `${text.slice(0, max - 1)}…` : text;
}

function MemoryNode({ data }: NodeProps<MemNode>) {
  const { node, derived, dimmed, selected } = data;
  const color = nodeColor(data);
  const revoked = isRevokedNode(node);

  let icon;
  let radius = 8;
  let background = "#111827";
  if (node.type === "source") {
    icon =
      node.data.status === "blocked" ? (
        <ShieldAlert className="h-3.5 w-3.5" />
      ) : node.data.source_type === "email" ? (
        <Mail className="h-3.5 w-3.5" />
      ) : (
        <FileText className="h-3.5 w-3.5" />
      );
  } else if (node.type === "action") {
    icon = <Bot className="h-3.5 w-3.5" />;
    radius = 6;
  } else {
    radius = derived ? 10 : 16;
    if (derived) {
      icon = <GitBranch className="h-3.5 w-3.5" />;
      background = "#1e1b3a";
    } else {
      icon = <span className="h-2 w-2 rounded-full" style={{ background: color }} />;
    }
  }

  return (
    <div
      className="w-56 px-3 py-2 text-left transition-opacity"
      style={{
        background,
        borderRadius: radius,
        border: `1.5px ${revoked ? "dashed" : "solid"} ${color}`,
        boxShadow: selected ? `0 0 0 3px ${COLORS.accent}66` : undefined,
        opacity: dimmed ? 0.25 : 1,
      }}
    >
      <Handle type="target" position={Position.Left} className="!h-1.5 !w-1.5 !border-0 !bg-muted" />
      <div className="flex items-center gap-1.5 font-mono text-[11px] font-semibold" style={{ color }}>
        {icon}
        {node.id}
        {node.type === "action" && node.data.flagged_by_rollback && <span>· FLAGGED</span>}
      </div>
      <p
        className={`mt-0.5 text-[12px] leading-snug text-primary ${revoked ? "line-through opacity-70" : ""}`}
        title={node.data.label}
      >
        {truncate(node.data.label)}
      </p>
      <Handle type="source" position={Position.Right} className="!h-1.5 !w-1.5 !border-0 !bg-muted" />
    </div>
  );
}

const nodeTypes = { memory: MemoryNode };

function GraphCanvas() {
  const { graph, rebuiltFacts, openDrawer, focusNodeId } = useCockpit();
  const { setCenter } = useReactFlow();
  const [showRevoked, setShowRevoked] = useState(true);
  const [selectedId, setSelectedId] = useState<string | null>(focusNodeId);

  const { nodes, edges } = useMemo(() => {
    if (!graph) return { nodes: [] as MemNode[], edges: [] as Edge[] };
    const visible = graph.nodes.filter((n) => showRevoked || !isRevokedNode(n));
    const visibleIds = new Set(visible.map((n) => n.id));
    const visibleEdges = graph.edges.filter((e) => visibleIds.has(e.source) && visibleIds.has(e.target));
    const positions = layoutGraph({ nodes: visible, edges: visibleEdges });
    const derived = derivedFactIds(graph);
    const related = selectedId ? lineage(visibleEdges, selectedId) : null;

    const rfNodes: MemNode[] = visible.map((n) => ({
      id: n.id,
      type: "memory",
      position: { x: positions.get(n.id)?.x ?? 0, y: positions.get(n.id)?.y ?? 0 },
      data: {
        node: n,
        derived: derived.has(n.id),
        rebuilt: n.type === "fact" && n.data.status === "active" && rebuiltFacts.has(n.id),
        dimmed: related !== null && !related.has(n.id),
        selected: n.id === selectedId,
      },
    }));

    const rfEdges: Edge[] = visibleEdges.map((e) => {
      const highlighted = related !== null && related.has(e.source) && related.has(e.target);
      const revoked = e.data.status === "revoked";
      const flagged = e.data.status === "flagged";
      const stroke = highlighted
        ? COLORS.accent
        : revoked
          ? COLORS.poisoned
          : flagged
            ? COLORS.rebuilt
            : COLORS.muted;
      return {
        id: e.id,
        source: e.source,
        target: e.target,
        animated: highlighted,
        markerEnd: { type: MarkerType.ArrowClosed, color: stroke },
        style: {
          stroke,
          strokeWidth: highlighted ? 2 : 1.25,
          strokeDasharray: revoked ? "5 4" : undefined,
          opacity: related !== null && !highlighted ? 0.15 : 1,
        },
      };
    });
    return { nodes: rfNodes, edges: rfEdges };
  }, [graph, showRevoked, selectedId, rebuiltFacts]);

  useEffect(() => {
    if (!focusNodeId) return;
    const target = nodes.find((n) => n.id === focusNodeId);
    if (target) void setCenter(target.position.x + 112, target.position.y + 30, { zoom: 1.2, duration: 400 });
    // Center only once, when arriving from "View in Graph".
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusNodeId, setCenter]);

  if (!graph) return null;
  if (graph.nodes.length === 0) {
    return <Empty>Memory is empty. Ingest a document in Tab 1 to build the provenance graph.</Empty>;
  }

  return (
    <div className="relative h-full w-full">
      <label className="absolute left-3 top-3 z-10 flex items-center gap-2 rounded-md border border-subtle bg-surface px-3 py-1.5 text-xs">
        <input
          type="checkbox"
          checked={showRevoked}
          onChange={(e) => setShowRevoked(e.target.checked)}
          className="accent-[#f43f5e]"
        />
        Show revoked nodes
      </label>
      <Legend />
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        forceColorMode="dark"
        fitView
        fitViewOptions={{ padding: 0.2 }}
        nodesDraggable={false}
        nodesConnectable={false}
        onNodeClick={(_, n) => {
          setSelectedId(n.id);
          openDrawer({ kind: n.data.node.type, id: n.id });
        }}
        onPaneClick={() => setSelectedId(null)}
        minZoom={0.2}
      >
        <Background color={COLORS.border} gap={24} />
        <Controls showInteractive={false} />
        <MiniMap pannable zoomable nodeColor={(n) => nodeColor((n as MemNode).data)} maskColor="#090d16cc" />
      </ReactFlow>
    </div>
  );
}

function Legend() {
  const items = [
    ["Active", COLORS.verified],
    ["Revoked", COLORS.poisoned],
    ["Rebuilt", COLORS.rebuilt],
    ["Derived", COLORS.derived],
    ["Agent action", COLORS.accent],
  ] as const;
  return (
    <ul className="absolute right-3 top-3 z-10 flex gap-3 rounded-md border border-subtle bg-surface px-3 py-1.5 text-xs">
      {items.map(([label, color]) => (
        <li key={label} className="flex items-center gap-1.5 text-secondary">
          <span className="h-2 w-2 rounded-full" style={{ background: color }} aria-hidden />
          {label}
        </li>
      ))}
    </ul>
  );
}

export function ProvenanceGraph() {
  const { graph, graphError } = useCockpit();
  return (
    <div className="flex h-full flex-col gap-3">
      {graphError && !graph && <EndpointNotice message={graphError} />}
      <div className="min-h-[32rem] flex-1 overflow-hidden rounded-card border border-subtle bg-canvas">
        <ReactFlowProvider>
          <GraphCanvas />
        </ReactFlowProvider>
      </div>
    </div>
  );
}
