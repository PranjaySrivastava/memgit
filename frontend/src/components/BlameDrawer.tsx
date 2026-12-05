"use client";

import {
  ArrowRight,
  Bot,
  FileText,
  GitBranch,
  Mail,
  Network,
  ShieldCheck,
  ShieldX,
  X,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { api, errorMessage, type BlameStep, type BlameTrace } from "@/lib/api";

import { useCockpit, type DrawerTarget } from "./CockpitProvider";
import { Badge, Button, EndpointNotice, factTone } from "./ui";

export const DRAWER_WIDTH = 420;

export function BlameDrawer() {
  const { drawer, closeDrawer, rollbackTarget } = useCockpit();

  useEffect(() => {
    // The rollback modal sits above the drawer and owns Escape while it is open.
    if (!drawer || rollbackTarget) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && closeDrawer();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [drawer, closeDrawer, rollbackTarget]);

  return (
    <aside
      aria-label="Blame inspector"
      aria-hidden={!drawer}
      style={{ width: DRAWER_WIDTH }}
      className={`fixed bottom-0 right-0 top-14 z-30 flex max-w-full flex-col border-l border-subtle bg-surface shadow-2xl transition-transform duration-200 ease-out ${
        drawer ? "translate-x-0" : "pointer-events-none translate-x-full"
      }`}
    >
      {drawer && (
        <>
          <header className="flex items-center justify-between border-b border-subtle px-4 py-3">
            <h2 className="text-[15px] font-semibold">
              {drawer.kind === "fact" ? "Blame Inspector" : drawer.kind === "source" ? "Source" : "Agent Action"}
            </h2>
            <Button variant="ghost" onClick={closeDrawer} aria-label="Close inspector">
              <X className="h-4 w-4" aria-hidden />
            </Button>
          </header>
          <div className="flex-1 overflow-y-auto p-4">
            <DrawerBody key={`${drawer.kind}:${drawer.id}`} target={drawer} />
          </div>
        </>
      )}
    </aside>
  );
}

function DrawerBody({ target }: { target: DrawerTarget }) {
  if (target.kind === "fact") return <FactInspector factId={target.id} />;
  if (target.kind === "source") return <SourceInspector sourceId={target.id} />;
  return <ActionInspector actionId={target.id} />;
}

type BlameState = { kind: "loading" } | { kind: "ok"; trace: BlameTrace } | { kind: "error"; message: string };

function FactInspector({ factId }: { factId: string }) {
  const { recordBlameLatency, rebuiltFacts, openRollback, viewInGraph, dataVersion } = useCockpit();
  const [state, setState] = useState<BlameState>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;
    api
      .blame(factId)
      .then((trace) => {
        if (cancelled) return;
        setState({ kind: "ok", trace });
        recordBlameLatency(trace.latency_ms);
      })
      .catch((err) => !cancelled && setState({ kind: "error", message: errorMessage(err) }));
    return () => {
      cancelled = true;
    };
  }, [factId, recordBlameLatency, dataVersion]);

  if (state.kind === "loading") {
    return <div className="h-40 animate-pulse rounded-md bg-elevated" aria-label="Tracing provenance" />;
  }
  if (state.kind === "error") return <EndpointNotice message={state.message} />;

  const { trace } = state;
  if (trace.status === "untraceable" && trace.chain.length === 0) {
    return <EndpointNotice message={`${factId} was not found in memory.`} />;
  }

  const target = trace.chain.find((s) => s.node_id === trace.fact_id);
  const sources = trace.chain.filter((s) => s.node_type === "source");
  const ancestors = trace.chain.filter((s) => s.node_type !== "source" && s.node_id !== trace.fact_id);
  const rebuilt = trace.status === "active" && rebuiltFacts.has(trace.fact_id);
  const statusLabel = rebuilt ? "REBUILT" : trace.status.toUpperCase();
  // Only active sources can be rolled back; a rolled_back source has nothing left to undo.
  const rollbackSource = sources.find((s) => s.label.endsWith(", active)"));
  const signaturesOk = trace.chain.every((s) => s.signature_valid);

  return (
    <div className="space-y-4">
      <div>
        <div className="flex items-center gap-2">
          <Badge tone="accent" mono>
            {trace.fact_id}
          </Badge>
          <Badge tone={trace.status === "untraceable" ? "rebuilt" : factTone(trace.status, rebuilt)}>
            {statusLabel}
          </Badge>
        </div>
        <p className={`mt-2 text-[14px] ${trace.status === "revoked" ? "text-secondary line-through" : ""}`}>
          {target?.label}
        </p>
      </div>

      <section aria-label="Provenance timeline">
        <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-secondary">Provenance Timeline</h3>
        <ol className="relative space-y-3 border-l border-subtle pl-4">
          {sources.map((s) => (
            <TimelineItem key={s.node_id} step={s} />
          ))}
          {ancestors.map((s) => (
            <TimelineItem key={s.node_id} step={s} />
          ))}
          {target && <TimelineItem step={target} current />}
        </ol>
      </section>

      {target?.text_span && (
        <section aria-label="Evidence">
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-secondary">Evidence</h3>
          <blockquote className="rounded-md border border-subtle bg-canvas p-3 font-mono text-xs leading-relaxed">
            “<mark className="rounded bg-accent/20 px-0.5 text-accent">{target.text_span}</mark>”
          </blockquote>
        </section>
      )}

      <dl className="space-y-1 rounded-md border border-subtle bg-canvas p-3 font-mono text-xs">
        <div className="flex justify-between">
          <dt className="text-secondary">Extractor</dt>
          <dd>{target?.extractor_version ?? "–"}</dd>
        </div>
        <div className="flex justify-between">
          <dt className="text-secondary">Signature</dt>
          <dd className={signaturesOk ? "text-verified" : "text-poisoned"}>
            Ed25519 {signaturesOk ? "Verified ✓" : "Invalid ✗"}
          </dd>
        </div>
        <div className="flex justify-between">
          <dt className="text-secondary">Trace Latency</dt>
          <dd className={trace.latency_ms < 100 ? "text-verified" : "text-poisoned"}>
            {trace.latency_ms.toFixed(1)} ms
          </dd>
        </div>
      </dl>

      <div className="flex flex-wrap gap-2">
        {rollbackSource && (
          <Button variant="danger" onClick={() => openRollback(rollbackSource.node_id)}>
            Inspect / Rollback {rollbackSource.node_id} <ArrowRight className="h-3.5 w-3.5" aria-hidden />
          </Button>
        )}
        <Button onClick={() => viewInGraph(trace.fact_id)}>
          View in Graph <ArrowRight className="h-3.5 w-3.5" aria-hidden />
        </Button>
      </div>
    </div>
  );
}

function TimelineItem({ step, current = false }: { step: BlameStep; current?: boolean }) {
  const Icon = step.node_type === "source" ? FileText : step.node_type === "derived_fact" ? GitBranch : Network;
  const color =
    step.node_type === "source" ? "text-secondary" : step.node_type === "derived_fact" ? "text-derived" : "text-accent";
  return (
    <li className="relative">
      <span
        className={`absolute -left-[1.4rem] top-1 h-2.5 w-2.5 rounded-full border-2 border-surface ${
          current ? "bg-accent" : "bg-muted"
        }`}
        aria-hidden
      />
      <p className="flex items-center gap-1.5 text-xs">
        <Icon className={`h-3.5 w-3.5 ${color}`} aria-hidden />
        <span className="font-mono font-medium">{step.node_id}</span>
        {step.signature_valid ? (
          <ShieldCheck className="h-3 w-3 text-verified" aria-label="Signature valid" />
        ) : (
          <ShieldX className="h-3 w-3 text-poisoned" aria-label="Signature invalid" />
        )}
      </p>
      <p className="mt-0.5 text-[13px] text-secondary">{step.label}</p>
    </li>
  );
}

function SourceInspector({ sourceId }: { sourceId: string }) {
  const { graph, openRollback, openDrawer, viewInGraph } = useCockpit();
  const node = graph?.nodes.find((n) => n.id === sourceId && n.type === "source");
  const facts = useMemo(
    () => [...new Set(graph?.edges.filter((e) => e.source === sourceId).map((e) => e.target) ?? [])],
    [graph, sourceId],
  );
  if (!node || node.type !== "source") return <EndpointNotice message={`${sourceId} was not found.`} />;
  const Icon = node.data.source_type === "email" ? Mail : FileText;

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <Icon className="h-4 w-4 text-secondary" aria-hidden />
        <Badge tone="accent" mono>
          {node.id}
        </Badge>
        <Badge tone={node.data.status === "active" ? "verified" : "poisoned"}>
          {node.data.status.replace("_", " ").toUpperCase()}
        </Badge>
        {!node.data.trusted && <Badge tone="rebuilt">UNTRUSTED</Badge>}
      </div>
      <p className="break-all font-mono text-[13px]">{node.data.label}</p>
      <p className="text-xs text-secondary">
        {node.data.source_type} · ingested {new Date(node.data.created_at).toLocaleString()}
      </p>
      <section>
        <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-secondary">
          Facts from this source ({facts.length})
        </h3>
        <div className="flex flex-wrap gap-1.5">
          {facts.map((id) => (
            <button
              key={id}
              type="button"
              onClick={() => openDrawer({ kind: "fact", id })}
              className="rounded-full border border-accent/40 bg-accent/10 px-2 py-0.5 font-mono text-xs text-accent hover:bg-accent/20"
            >
              {id}
            </button>
          ))}
        </div>
      </section>
      <div className="flex flex-wrap gap-2">
        {node.data.status === "active" && (
          <Button variant="danger" onClick={() => openRollback(node.id)}>
            Preview Rollback
          </Button>
        )}
        <Button onClick={() => viewInGraph(node.id)}>
          View in Graph <ArrowRight className="h-3.5 w-3.5" aria-hidden />
        </Button>
      </div>
    </div>
  );
}

function ActionInspector({ actionId }: { actionId: string }) {
  const { graph, openDrawer } = useCockpit();
  const node = graph?.nodes.find((n) => n.id === actionId && n.type === "action");
  if (!node || node.type !== "action") return <EndpointNotice message={`${actionId} was not found.`} />;
  const cited = graph?.edges.filter((e) => e.target === actionId).map((e) => e.source) ?? [];

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <Bot className="h-4 w-4 text-accent" aria-hidden />
        <Badge tone={node.data.flagged_by_rollback ? "rebuilt" : "accent"} mono>
          {node.id}
        </Badge>
        {node.data.flagged_by_rollback && (
          <Badge tone="rebuilt">FLAGGED by {node.data.flagged_by_rollback}</Badge>
        )}
      </div>
      <div>
        <h3 className="text-xs font-semibold uppercase tracking-wide text-secondary">Query</h3>
        <p className="mt-1 text-[14px]">{node.data.label}</p>
      </div>
      <div>
        <h3 className="text-xs font-semibold uppercase tracking-wide text-secondary">Response</h3>
        <p className="mt-1 whitespace-pre-wrap text-[14px]">{node.data.response}</p>
      </div>
      <div>
        <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-secondary">Cited facts</h3>
        <div className="flex flex-wrap gap-1.5">
          {cited.map((id) => (
            <button
              key={id}
              type="button"
              onClick={() => openDrawer({ kind: "fact", id })}
              className="rounded-full border border-accent/40 bg-accent/10 px-2 py-0.5 font-mono text-xs text-accent hover:bg-accent/20"
            >
              {id}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
