import type { GraphEdge, GraphNode, ProvenanceGraph } from "./api";

export const COLUMN_GAP = 300;
export const ROW_GAP = 110;

export interface Positioned {
  id: string;
  column: number;
  x: number;
  y: number;
}

/** IDs of facts that have at least one parent fact (multi-hop / derived beliefs). */
export function derivedFactIds(graph: ProvenanceGraph): Set<string> {
  const factIds = new Set(graph.nodes.filter((n) => n.type === "fact").map((n) => n.id));
  const derived = new Set<string>();
  for (const edge of graph.edges) {
    if (factIds.has(edge.source) && factIds.has(edge.target)) derived.add(edge.target);
  }
  return derived;
}

/**
 * Layered left-to-right layout: sources in column 0, facts by derivation depth,
 * agent actions in the last column. Rows are ordered by node ID for stability.
 */
export function layoutGraph(graph: ProvenanceGraph): Map<string, Positioned> {
  const byId = new Map(graph.nodes.map((n) => [n.id, n]));
  const parents = new Map<string, string[]>();
  for (const edge of graph.edges) {
    const target = byId.get(edge.target);
    const source = byId.get(edge.source);
    if (target?.type === "fact" && source?.type === "fact") {
      parents.set(edge.target, [...(parents.get(edge.target) ?? []), edge.source]);
    }
  }

  const depth = new Map<string, number>();
  const visiting = new Set<string>();
  const factDepth = (id: string): number => {
    const known = depth.get(id);
    if (known !== undefined) return known;
    if (visiting.has(id)) return 1; // defensive: break unexpected cycles
    visiting.add(id);
    const ps = parents.get(id) ?? [];
    const d = ps.length ? 1 + Math.max(...ps.map(factDepth)) : 1;
    visiting.delete(id);
    depth.set(id, d);
    return d;
  };

  const columnOf = new Map<string, number>();
  let maxFactColumn = 1;
  for (const node of graph.nodes) {
    if (node.type === "source") columnOf.set(node.id, 0);
    if (node.type === "fact") {
      const d = factDepth(node.id);
      columnOf.set(node.id, d);
      maxFactColumn = Math.max(maxFactColumn, d);
    }
  }
  for (const node of graph.nodes) {
    if (node.type === "action") columnOf.set(node.id, maxFactColumn + 1);
  }

  const columns = new Map<number, string[]>();
  for (const [id, col] of columnOf) columns.set(col, [...(columns.get(col) ?? []), id]);

  const positions = new Map<string, Positioned>();
  for (const [col, ids] of columns) {
    ids.sort((a, b) => a.localeCompare(b, undefined, { numeric: true }));
    ids.forEach((id, row) => {
      positions.set(id, { id, column: col, x: col * COLUMN_GAP, y: row * ROW_GAP });
    });
  }
  return positions;
}

/** All nodes reachable upstream (ancestors) and downstream (descendants) of `id`. */
export function lineage(edges: GraphEdge[], id: string): Set<string> {
  const up = new Map<string, string[]>();
  const down = new Map<string, string[]>();
  for (const e of edges) {
    up.set(e.target, [...(up.get(e.target) ?? []), e.source]);
    down.set(e.source, [...(down.get(e.source) ?? []), e.target]);
  }
  const seen = new Set<string>([id]);
  for (const adjacency of [up, down]) {
    const stack = [id];
    while (stack.length) {
      const cur = stack.pop() as string;
      for (const next of adjacency.get(cur) ?? []) {
        if (!seen.has(next)) {
          seen.add(next);
          stack.push(next);
        }
      }
    }
  }
  return seen;
}

/** True for nodes hidden when "Show revoked nodes" is off. */
export function isRevokedNode(node: GraphNode): boolean {
  if (node.type === "fact") return node.data.status === "revoked";
  if (node.type === "source") return node.data.status !== "active";
  return false;
}

export interface Metrics {
  activeFacts: number;
  revokedFacts: number;
  sources: number;
  actions: number;
  flaggedActions: number;
}

export function computeMetrics(graph: ProvenanceGraph): Metrics {
  const m: Metrics = { activeFacts: 0, revokedFacts: 0, sources: 0, actions: 0, flaggedActions: 0 };
  for (const node of graph.nodes) {
    if (node.type === "fact") {
      if (node.data.status === "active") m.activeFacts += 1;
      else if (node.data.status === "revoked") m.revokedFacts += 1;
    } else if (node.type === "source") {
      m.sources += 1;
    } else {
      m.actions += 1;
      if (node.data.flagged_by_rollback) m.flaggedActions += 1;
    }
  }
  return m;
}

/** Shorten a hash for display: `9f86d081…3b2a`. */
export function shortHash(hash: string, head = 8, tail = 4): string {
  if (hash.length <= head + tail + 1) return hash;
  return `${hash.slice(0, head)}…${hash.slice(-tail)}`;
}
