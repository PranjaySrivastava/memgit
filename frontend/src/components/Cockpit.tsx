"use client";

import { AlertTriangle, CheckCircle2, X, XCircle } from "lucide-react";

import { AgentChat } from "./AgentChat";
import { BlameDrawer } from "./BlameDrawer";
import { CockpitProvider, useCockpit } from "./CockpitProvider";
import { IngestionLab } from "./IngestionLab";
import { MetricsStrip } from "./MetricsStrip";
import { ProvenanceGraph } from "./ProvenanceGraph";
import { RollbackCenter } from "./RollbackCenter";
import { RollbackDiffModal } from "./RollbackDiffModal";
import { SecurityLogConsole } from "./SecurityLogConsole";
import { TopCommandBar } from "./TopCommandBar";
import { EndpointNotice } from "./ui";

function Toasts() {
  const { toasts, dismissToast } = useCockpit();
  const icons = {
    success: <CheckCircle2 className="h-4 w-4 text-verified" aria-hidden />,
    error: <XCircle className="h-4 w-4 text-poisoned" aria-hidden />,
    warning: <AlertTriangle className="h-4 w-4 text-rebuilt" aria-hidden />,
  };
  return (
    <div aria-live="polite" className="fixed bottom-4 left-4 z-[60] flex w-96 max-w-[calc(100vw-2rem)] flex-col gap-2">
      {toasts.map((t) => (
        <div
          key={t.id}
          role={t.tone === "error" ? "alert" : "status"}
          className="flex items-start gap-2 rounded-card border border-subtle bg-elevated px-3 py-2 text-[13px] shadow-2xl"
        >
          {icons[t.tone]}
          <span className="flex-1">{t.message}</span>
          <button type="button" onClick={() => dismissToast(t.id)} aria-label="Dismiss notification" className="text-muted hover:text-primary">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      ))}
    </div>
  );
}

function BackendBanner() {
  const { graph, graphError } = useCockpit();
  if (graph || !graphError) return null;
  return (
    <div className="px-4 pt-3">
      <EndpointNotice
        message={`${graphError}. Start the backend with: uvicorn backend.api.main:app --reload --port 8000`}
      />
    </div>
  );
}

function Panels() {
  const { tab, focusNodeId } = useCockpit();
  return (
    <main className="flex-1 overflow-y-auto p-4">
      <div role="tabpanel" hidden={tab !== "demo"} className="grid gap-4 lg:grid-cols-2">
        <IngestionLab />
        <AgentChat />
      </div>
      {tab === "graph" && (
        <div role="tabpanel" className="h-[calc(100vh-8.5rem)]">
          <ProvenanceGraph key={focusNodeId ?? "graph"} />
        </div>
      )}
      <div role="tabpanel" hidden={tab !== "rollback"}>
        <RollbackCenter />
      </div>
      <div role="tabpanel" hidden={tab !== "security"}>
        <SecurityLogConsole />
      </div>
    </main>
  );
}

export function Cockpit() {
  return (
    <CockpitProvider>
      <div className="flex h-screen flex-col">
        <TopCommandBar />
        <MetricsStrip />
        <BackendBanner />
        <Panels />
      </div>
      <BlameDrawer />
      <RollbackDiffModal />
      <Toasts />
    </CockpitProvider>
  );
}
