"use client";

import { FileText, History, Mail, Undo2 } from "lucide-react";
import { useMemo, useState } from "react";

import { useCockpit } from "./CockpitProvider";
import { Badge, Button, Card, Empty, EndpointNotice } from "./ui";

const FILTERS = [
  { id: "all", label: "All" },
  { id: "active", label: "Active" },
  { id: "rolled_back", label: "Rolled Back" },
  { id: "blocked", label: "Blocked" },
] as const;

type Filter = (typeof FILTERS)[number]["id"];

export function RollbackCenter() {
  const { graph, graphError, openRollback, openDrawer, rollbackHistory } = useCockpit();
  const [filter, setFilter] = useState<Filter>("all");

  const sources = useMemo(() => {
    if (!graph) return [];
    const factCounts = new Map<string, Set<string>>();
    for (const e of graph.edges) {
      if (!factCounts.has(e.source)) factCounts.set(e.source, new Set());
      factCounts.get(e.source)?.add(e.target);
    }
    return graph.nodes
      .filter((n) => n.type === "source")
      .map((n) => ({ node: n, facts: factCounts.get(n.id)?.size ?? 0 }));
  }, [graph]);

  const rows = sources.filter(({ node }) => filter === "all" || node.data.status === filter);

  return (
    <div className="grid gap-4 xl:grid-cols-[1fr_22rem]">
      <Card
        title="Source Registry"
        icon={<Undo2 className="h-4 w-4 text-accent" aria-hidden />}
        actions={
          <div role="radiogroup" aria-label="Filter sources" className="flex gap-1">
            {FILTERS.map((f) => (
              <button
                key={f.id}
                type="button"
                role="radio"
                aria-checked={filter === f.id}
                onClick={() => setFilter(f.id)}
                className={`rounded-md px-2.5 py-1 text-xs ${
                  filter === f.id ? "bg-elevated text-primary" : "text-secondary hover:text-primary"
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>
        }
      >
        {graphError && !graph && <EndpointNotice message={graphError} />}
        {graph && rows.length === 0 && <Empty>No sources match this filter.</Empty>}
        {rows.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[13px]">
              <thead className="text-xs text-secondary">
                <tr className="border-b border-subtle">
                  <th className="py-2 pr-3 font-medium">Source</th>
                  <th className="py-2 pr-3 font-medium">URI</th>
                  <th className="py-2 pr-3 font-medium">Facts</th>
                  <th className="py-2 pr-3 font-medium">Trust</th>
                  <th className="py-2 pr-3 font-medium">Status</th>
                  <th className="py-2 font-medium">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map(({ node, facts }) => {
                  const Icon = node.data.source_type === "email" ? Mail : FileText;
                  const active = node.data.status === "active";
                  return (
                    <tr key={node.id} className="border-b border-subtle/60 last:border-0">
                      <td className="py-2 pr-3">
                        <button
                          type="button"
                          onClick={() => openDrawer({ kind: "source", id: node.id })}
                          className="flex items-center gap-1.5 font-mono text-accent hover:underline"
                        >
                          <Icon className="h-3.5 w-3.5 text-secondary" aria-hidden />
                          {node.id}
                        </button>
                      </td>
                      <td className={`max-w-xs truncate py-2 pr-3 font-mono text-xs ${active ? "" : "line-through text-muted"}`}>
                        {node.data.label}
                      </td>
                      <td className="py-2 pr-3 font-mono">{facts}</td>
                      <td className="py-2 pr-3">
                        {node.data.trusted ? <Badge tone="verified">trusted</Badge> : <Badge tone="rebuilt">untrusted</Badge>}
                      </td>
                      <td className="py-2 pr-3">
                        <Badge tone={active ? "verified" : "poisoned"}>{node.data.status.replace("_", " ").toUpperCase()}</Badge>
                      </td>
                      <td className="py-2 text-right">
                        {active && (
                          <Button variant="danger" onClick={() => openRollback(node.id)}>
                            Preview Rollback
                          </Button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card title="Rollback History" icon={<History className="h-4 w-4 text-accent" aria-hidden />}>
        {rollbackHistory.length === 0 ? (
          <Empty>No rollbacks this session.</Empty>
        ) : (
          <ol className="space-y-2">
            {rollbackHistory.map((d, i) => (
              <li key={`${d.source_id}-${i}`} className="rounded-md border border-subtle bg-canvas p-3 text-xs">
                <p className="flex items-center justify-between font-mono">
                  <span className="font-semibold text-poisoned">{d.source_id}</span>
                  <span className="text-muted">{d.latency_ms.toFixed(1)} ms</span>
                </p>
                <p className="mt-1 text-secondary">
                  <span className="text-poisoned">{d.revoked_facts.length} revoked</span> ·{" "}
                  <span className="text-rebuilt">{d.rebuilt_facts.length} rebuilt</span> ·{" "}
                  <span className="text-rebuilt">{d.flagged_actions.length} flagged</span>
                </p>
              </li>
            ))}
          </ol>
        )}
      </Card>
    </div>
  );
}
