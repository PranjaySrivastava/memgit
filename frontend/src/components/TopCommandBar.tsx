"use client";

import { AlertTriangle, CircleDot, GitBranch, Loader2, RotateCcw, WifiOff } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { TABS, useCockpit } from "./CockpitProvider";
import { Button } from "./ui";

function ChainPill() {
  const { verify, refreshVerify, setTab, graph } = useCockpit();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  let pill;
  if (verify.kind === "loading") {
    pill = (
      <span className="flex items-center gap-1.5 text-secondary">
        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden /> Verifying…
      </span>
    );
  } else if (verify.kind === "error") {
    pill = (
      <span className="flex items-center gap-1.5 text-muted">
        <WifiOff className="h-3.5 w-3.5" aria-hidden /> Chain status unavailable
      </span>
    );
  } else if (verify.result.valid) {
    pill = (
      <span className="flex items-center gap-1.5 text-verified">
        <CircleDot className="h-3.5 w-3.5" aria-hidden />
        Chain Intact ({verify.result.checked}/{verify.result.checked})
      </span>
    );
  } else {
    pill = (
      <span className="flex items-center gap-1.5 font-semibold text-poisoned">
        <AlertTriangle className="h-3.5 w-3.5" aria-hidden />
        TAMPER DETECTED @ #{verify.result.broken_seq ?? "?"}
      </span>
    );
  }

  const tampered = verify.kind === "ok" && !verify.result.valid;

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        aria-expanded={open}
        aria-haspopup="dialog"
        onClick={() => {
          setOpen((o) => !o);
          void refreshVerify();
        }}
        className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
          tampered
            ? "animate-pulse border-poisoned/60 bg-poisoned/10"
            : "border-subtle bg-elevated hover:border-focus/60"
        }`}
      >
        {pill}
      </button>
      {open && (
        <div
          role="dialog"
          aria-label="Verification summary"
          className="absolute right-0 top-10 z-40 w-80 rounded-card border border-subtle bg-elevated p-4 shadow-2xl"
        >
          <h3 className="text-[15px] font-semibold">Verification Summary</h3>
          {verify.kind === "ok" ? (
            <dl className="mt-3 space-y-1.5 text-[13px]">
              <Row label="Entries checked">
                {verify.result.checked}/{verify.result.checked}
              </Row>
              <Row label="Status">
                <span className={verify.result.valid ? "text-verified" : "text-poisoned"}>
                  {verify.result.valid ? "Hash chain + Ed25519 valid" : "Broken"}
                </span>
              </Row>
              {!verify.result.valid && (
                <Row label="Broken seq">
                  <span className="text-poisoned">#{verify.result.broken_seq}</span>
                </Row>
              )}
              <Row label="Sources tracked">{graph?.nodes.filter((n) => n.type === "source").length ?? 0}</Row>
              <Row label="Verify latency">{verify.latencyMs.toFixed(1)} ms</Row>
              {verify.result.error && (
                <p className="mt-2 break-words font-mono text-xs text-poisoned">{verify.result.error}</p>
              )}
            </dl>
          ) : (
            <p className="mt-2 text-[13px] text-secondary">
              {verify.kind === "error" ? verify.message : "Checking…"}
            </p>
          )}
          {tampered && (
            <Button
              variant="danger"
              className="mt-3 w-full"
              onClick={() => {
                setOpen(false);
                setTab("security");
              }}
            >
              Jump to Security Log
            </Button>
          )}
        </div>
      )}
    </div>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-3">
      <dt className="text-secondary">{label}</dt>
      <dd className="font-mono">{children}</dd>
    </div>
  );
}

function ResetButton() {
  const { resetDemo } = useCockpit();
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);

  if (!confirming) {
    return (
      <Button variant="ghost" onClick={() => setConfirming(true)}>
        <RotateCcw className="h-3.5 w-3.5" aria-hidden /> Reset Demo
      </Button>
    );
  }
  return (
    <div className="flex items-center gap-2 text-xs">
      <span className="text-secondary">Reset to clean Acme Corp state?</span>
      <Button
        variant="danger"
        loading={busy}
        onClick={async () => {
          setBusy(true);
          await resetDemo();
          setBusy(false);
          setConfirming(false);
        }}
      >
        Reset
      </Button>
      <Button variant="ghost" onClick={() => setConfirming(false)} disabled={busy}>
        Cancel
      </Button>
    </div>
  );
}

export function TopCommandBar() {
  const { tab, setTab } = useCockpit();
  return (
    <header className="flex h-14 shrink-0 items-center gap-4 border-b border-subtle bg-canvas px-4">
      <div className="flex min-w-0 items-center gap-3">
        <GitBranch className="h-5 w-5 text-accent" aria-hidden />
        <span className="text-lg font-semibold">MemGit</span>
        <span className="hidden truncate rounded-md border border-subtle px-2 py-0.5 text-xs text-secondary lg:inline">
          Acme Corp Finance Agent
        </span>
      </div>
      <nav aria-label="Cockpit sections" className="mx-auto flex gap-1" role="tablist">
        {TABS.map((t, i) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`rounded-md px-3 py-1.5 text-[13px] font-medium transition-colors ${
              tab === t.id
                ? "bg-elevated text-primary"
                : "text-secondary hover:bg-elevated/60 hover:text-primary"
            }`}
          >
            {i + 1}. {t.label}
          </button>
        ))}
      </nav>
      <div className="flex items-center gap-2">
        <ChainPill />
        <ResetButton />
      </div>
    </header>
  );
}
