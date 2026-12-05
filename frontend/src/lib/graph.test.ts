import { describe, expect, it } from "vitest";

import type { ProvenanceGraph } from "./api";
import {
  COLUMN_GAP,
  computeMetrics,
  derivedFactIds,
  isRevokedNode,
  layoutGraph,
  lineage,
  shortHash,
} from "./graph";

const source = (id: string, status = "active") => ({
  id,
  type: "source" as const,
  data: { label: `${id}.txt`, source_type: "document", trusted: true, status, created_at: "" },
});
const fact = (id: string, status = "active") => ({
  id,
  type: "fact" as const,
  data: { label: id, entity: null, extractor_version: "v1", text_span: id, status, created_at: "" },
});
const action = (id: string, flagged: string | null = null) => ({
  id,
  type: "action" as const,
  data: { label: "q", response: "a", flagged_by_rollback: flagged, created_at: "" },
});
const edge = (s: string, t: string, status = "active") => ({
  id: `${s}->${t}`,
  source: s,
  target: t,
  data: { status },
});

// SRC-001 -> FACT-001 -> FACT-003 (derived) -> ACT-001
// SRC-002 -> FACT-002 (revoked)
const graph: ProvenanceGraph = {
  nodes: [
    source("SRC-001"),
    source("SRC-002", "rolled_back"),
    fact("FACT-001"),
    fact("FACT-002", "revoked"),
    fact("FACT-003"),
    action("ACT-001", "SRC-002"),
  ],
  edges: [
    edge("SRC-001", "FACT-001"),
    edge("SRC-002", "FACT-002", "revoked"),
    edge("FACT-001", "FACT-003"),
    edge("FACT-003", "ACT-001"),
  ],
};

describe("derivedFactIds", () => {
  it("marks facts with a parent fact as derived", () => {
    expect([...derivedFactIds(graph)]).toEqual(["FACT-003"]);
  });
});

describe("layoutGraph", () => {
  const pos = layoutGraph(graph);

  it("places sources, facts by depth, and actions in successive columns", () => {
    expect(pos.get("SRC-001")?.column).toBe(0);
    expect(pos.get("FACT-001")?.column).toBe(1);
    expect(pos.get("FACT-003")?.column).toBe(2);
    expect(pos.get("ACT-001")?.column).toBe(3);
    expect(pos.get("ACT-001")?.x).toBe(3 * COLUMN_GAP);
  });

  it("stacks nodes in a column in ID order", () => {
    expect(pos.get("SRC-001")?.y).toBeLessThan(pos.get("SRC-002")?.y ?? 0);
  });

  it("survives a dependency cycle", () => {
    const cyclic: ProvenanceGraph = {
      nodes: [fact("FACT-A"), fact("FACT-B")],
      edges: [edge("FACT-A", "FACT-B"), edge("FACT-B", "FACT-A")],
    };
    expect(layoutGraph(cyclic).size).toBe(2);
  });
});

describe("lineage", () => {
  it("collects ancestors and descendants but not siblings", () => {
    const related = lineage(graph.edges, "FACT-001");
    expect([...related].sort()).toEqual(["ACT-001", "FACT-001", "FACT-003", "SRC-001"]);
    expect(related.has("SRC-002")).toBe(false);
  });
});

describe("isRevokedNode", () => {
  it("treats revoked facts and non-active sources as revoked", () => {
    expect(isRevokedNode(fact("F", "revoked"))).toBe(true);
    expect(isRevokedNode(source("S", "rolled_back"))).toBe(true);
    expect(isRevokedNode(fact("F"))).toBe(false);
    expect(isRevokedNode(action("A", "SRC-1"))).toBe(false);
  });
});

describe("computeMetrics", () => {
  it("counts facts, sources, and flagged actions", () => {
    expect(computeMetrics(graph)).toEqual({
      activeFacts: 2,
      revokedFacts: 1,
      sources: 2,
      actions: 1,
      flaggedActions: 1,
    });
  });
});

describe("shortHash", () => {
  it("truncates long hashes and keeps short ones", () => {
    expect(shortHash("9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08")).toBe(
      "9f86d081…0a08",
    );
    expect(shortHash("abc")).toBe("abc");
  });
});
