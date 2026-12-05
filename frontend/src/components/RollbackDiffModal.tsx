"use client";

import { AlertTriangle, Minus, RefreshCw } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { api, errorMessage, type RollbackDiff } from "@/lib/api";

import { useCockpit } from "./CockpitProvider";
import { Button, EndpointNotice } from "./ui";

type PreviewState = { kind: "loading" } | { kind: "ok"; diff: RollbackDiff } | { kind: "error"; message: string };

export function RollbackDiffModal() {
  const { rollbackTarget, closeRollback } = useCockpit();
  if (!rollbackTarget) return null;
  return <ModalBody key={rollbackTarget} sourceId={rollbackTarget} onClose={closeRollback} />;
}

function ModalBody({ sourceId, onClose }: { sourceId: string; onClose: () => void }) {
  const { applyRollback } = useCockpit();
  const [state, setState] = useState<PreviewState>({ kind: "loading" });
  const [applying, setApplying] = useState(false);
  const dialogRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .rollback(sourceId, true)
      .then((diff) => !cancelled && setState({ kind: "ok", diff }))
      .catch((err) => !cancelled && setState({ kind: "error", message: errorMessage(err) }));
    return () => {
      cancelled = true;
    };
  }, [sourceId]);

  useEffect(() => {
    dialogRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && !applying && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [applying, onClose]);

  const confirm = async () => {
    setApplying(true);
    const diff = await applyRollback(sourceId);
    setApplying(false);
    if (diff) onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4" onClick={() => !applying && onClose()}>
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="rollback-title"
        tabIndex={-1}
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-lg rounded-card border border-subtle bg-elevated shadow-2xl focus:outline-none"
      >
        <header className="border-b border-subtle px-5 py-4">
          <h2 id="rollback-title" className="text-[15px] font-semibold">
            Surgical Rollback Preview · <span className="font-mono text-poisoned">{sourceId}</span>
          </h2>
          <p className="mt-1 text-xs text-secondary">Nothing changes until you confirm.</p>
        </header>

        <div className="space-y-3 px-5 py-4">
          {state.kind === "loading" && <div className="h-32 animate-pulse rounded-md bg-surface" />}
          {state.kind === "error" && <EndpointNotice message={state.message} />}
          {state.kind === "ok" && (
            <>
              <DiffSection
                icon={<Minus className="h-4 w-4" aria-hidden />}
                tone="text-poisoned border-poisoned/40"
                title="Facts to Revoke"
                hint="No other valid source supports them."
                ids={state.diff.revoked_facts}
              />
              <DiffSection
                icon={<RefreshCw className="h-4 w-4" aria-hidden />}
                tone="text-rebuilt border-rebuilt/40"
                title="Facts to Rebuild"
                hint="Kept: still supported by another active source."
                ids={state.diff.rebuilt_facts}
              />
              <DiffSection
                icon={<AlertTriangle className="h-4 w-4" aria-hidden />}
                tone="text-rebuilt border-rebuilt/40"
                title="Flagged Past Actions"
                hint="Agent answers that relied on revoked facts need human follow-up."
                ids={state.diff.flagged_actions}
              />
              <p className="text-right font-mono text-xs text-muted">
                preview computed in {state.diff.latency_ms.toFixed(1)} ms
              </p>
            </>
          )}
        </div>

        <footer className="flex justify-end gap-2 border-t border-subtle px-5 py-3">
          <Button variant="ghost" onClick={onClose} disabled={applying}>
            Cancel
          </Button>
          <Button variant="danger" onClick={confirm} loading={applying} disabled={state.kind !== "ok"}>
            Confirm Surgical Rollback
          </Button>
        </footer>
      </div>
    </div>
  );
}

function DiffSection({
  icon,
  tone,
  title,
  hint,
  ids,
}: {
  icon: ReactNode;
  tone: string;
  title: string;
  hint: string;
  ids: string[];
}) {
  return (
    <section className={`rounded-md border bg-surface p-3 ${tone.split(" ")[1]}`}>
      <h3 className={`flex items-center gap-2 text-[13px] font-semibold ${tone.split(" ")[0]}`}>
        {icon}
        {title} ({ids.length})
      </h3>
      <p className="mt-0.5 text-xs text-secondary">{hint}</p>
      {ids.length > 0 && (
        <ul className="mt-2 flex flex-wrap gap-1.5">
          {ids.map((id) => (
            <li key={id} className={`rounded-full border px-2 py-0.5 font-mono text-xs ${tone}`}>
              {id}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
