"use client";

import { useMemo } from "react";

import { computeMetrics } from "@/lib/graph";

import { useCockpit } from "./CockpitProvider";

const BLAME_SLA_MS = 100;

function Metric({ label, value, tone }: { label: string; value: string; tone: string }) {
  return (
    <div className="flex items-center gap-2 rounded-full border border-subtle bg-surface px-3 py-1 text-xs">
      <span className="text-secondary">{label}</span>
      <span className={`font-mono font-semibold ${tone}`}>{value}</span>
    </div>
  );
}

export function MetricsStrip() {
  const { graph, rebuiltFacts, lastBlameLatency } = useCockpit();
  const metrics = useMemo(() => (graph ? computeMetrics(graph) : null), [graph]);
  const rebuilt = useMemo(() => {
    if (!graph) return 0;
    const active = new Set(
      graph.nodes.filter((n) => n.type === "fact" && n.data.status === "active").map((n) => n.id),
    );
    return [...rebuiltFacts].filter((id) => active.has(id)).length;
  }, [graph, rebuiltFacts]);

  const latencyTone =
    lastBlameLatency === null
      ? "text-muted"
      : lastBlameLatency < BLAME_SLA_MS
        ? "text-verified"
        : "text-poisoned";

  return (
    <div
      aria-label="Memory metrics"
      className="flex h-11 shrink-0 items-center gap-2 overflow-x-auto border-b border-subtle px-4"
    >
      <Metric label="Active Facts" value={metrics ? String(metrics.activeFacts) : "–"} tone="text-verified" />
      <Metric label="Revoked" value={metrics ? String(metrics.revokedFacts) : "–"} tone="text-poisoned" />
      <Metric label="Rebuilt" value={metrics ? String(rebuilt) : "–"} tone="text-rebuilt" />
      <Metric
        label="Last Blame Latency"
        value={lastBlameLatency === null ? "–" : `${lastBlameLatency.toFixed(1)} ms`}
        tone={latencyTone}
      />
      <span className="ml-auto hidden text-xs text-muted md:inline">SLA: blame &lt; {BLAME_SLA_MS} ms</span>
    </div>
  );
}
