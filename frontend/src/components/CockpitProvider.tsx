"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from "react";

import {
  api,
  ApiError,
  errorMessage,
  type AgentResponse,
  type ProvenanceGraph,
  type RollbackDiff,
  type SnapshotInfo,
  type VerifyResult,
} from "@/lib/api";

export const TABS = [
  { id: "demo", label: "Live Demo & Chat" },
  { id: "graph", label: "Provenance Graph" },
  { id: "rollback", label: "Rollback Center" },
  { id: "security", label: "Security Log" },
] as const;

export type TabId = (typeof TABS)[number]["id"];

const TAB_IDS = new Set<string>(TABS.map((t) => t.id));
const VERIFY_POLL_MS = 10_000;

export type DrawerTarget =
  | { kind: "fact"; id: string }
  | { kind: "source"; id: string }
  | { kind: "action"; id: string };

export type ChatMessage =
  | { id: string; role: "user"; text: string }
  | { id: string; role: "agent"; response: AgentResponse; at: string }
  | { id: string; role: "error"; text: string };

export interface Toast {
  id: number;
  tone: "success" | "error" | "warning";
  message: string;
}

export type VerifyState =
  | { kind: "loading" }
  | { kind: "ok"; result: VerifyResult; latencyMs: number }
  | { kind: "error"; message: string };

interface CockpitState {
  tab: TabId;
  setTab: (tab: TabId) => void;

  graph: ProvenanceGraph | null;
  graphError: string | null;
  verify: VerifyState;
  refresh: () => Promise<void>;
  refreshVerify: () => Promise<VerifyResult | null>;
  dataVersion: number;

  rebuiltFacts: ReadonlySet<string>;
  lastBlameLatency: number | null;
  recordBlameLatency: (ms: number) => void;

  chat: ChatMessage[];
  addChat: (message: ChatMessage) => void;

  drawer: DrawerTarget | null;
  openDrawer: (target: DrawerTarget) => void;
  closeDrawer: () => void;
  focusNodeId: string | null;
  viewInGraph: (nodeId: string) => void;

  rollbackTarget: string | null;
  openRollback: (sourceId: string) => void;
  closeRollback: () => void;
  rollbackHistory: RollbackDiff[];
  applyRollback: (sourceId: string) => Promise<RollbackDiff | null>;
  clearRollbackState: () => void;

  snapshots: SnapshotInfo[];
  addSnapshot: (snapshot: SnapshotInfo) => void;

  resetDemo: () => Promise<void>;

  toasts: Toast[];
  notify: (tone: Toast["tone"], message: string) => void;
  dismissToast: (id: number) => void;
}

const CockpitContext = createContext<CockpitState | null>(null);

export function useCockpit(): CockpitState {
  const ctx = useContext(CockpitContext);
  if (!ctx) throw new Error("useCockpit must be used inside <CockpitProvider>");
  return ctx;
}

function subscribeHash(onChange: () => void): () => void {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

function readHashTab(): TabId {
  const hash = window.location.hash.replace(/^#/, "");
  return (TAB_IDS.has(hash) ? hash : "demo") as TabId;
}

export function CockpitProvider({ children }: { children: ReactNode }) {
  const tab = useSyncExternalStore(subscribeHash, readHashTab, () => "demo" as TabId);
  const [focusNodeId, setFocusNodeId] = useState<string | null>(null);
  const setTab = useCallback((next: TabId) => {
    // A "View in Graph" focus applies to one visit; drop it once the user leaves the graph.
    if (next !== "graph") setFocusNodeId(null);
    window.location.hash = next;
  }, []);

  const [graph, setGraph] = useState<ProvenanceGraph | null>(null);
  const [graphError, setGraphError] = useState<string | null>(null);
  const [verify, setVerify] = useState<VerifyState>({ kind: "loading" });
  const [dataVersion, setDataVersion] = useState(0);
  const [rebuiltFacts, setRebuiltFacts] = useState<ReadonlySet<string>>(new Set());
  const [lastBlameLatency, setLastBlameLatency] = useState<number | null>(null);
  const [chat, setChat] = useState<ChatMessage[]>([]);
  const [drawer, setDrawer] = useState<DrawerTarget | null>(null);
  const [rollbackTarget, setRollbackTarget] = useState<string | null>(null);
  const [rollbackHistory, setRollbackHistory] = useState<RollbackDiff[]>([]);
  const [snapshots, setSnapshots] = useState<SnapshotInfo[]>([]);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const toastSeq = useRef(0);

  const notify = useCallback((tone: Toast["tone"], message: string) => {
    toastSeq.current += 1;
    const id = toastSeq.current;
    setToasts((prev) => [...prev.slice(-3), { id, tone, message }]);
    window.setTimeout(() => setToasts((prev) => prev.filter((t) => t.id !== id)), 5000);
  }, []);
  const dismissToast = useCallback(
    (id: number) => setToasts((prev) => prev.filter((t) => t.id !== id)),
    [],
  );

  const refreshVerify = useCallback(async (): Promise<VerifyResult | null> => {
    const start = performance.now();
    try {
      const result = await api.verify();
      setVerify({ kind: "ok", result, latencyMs: performance.now() - start });
      return result;
    } catch (err) {
      setVerify({ kind: "error", message: errorMessage(err) });
      return null;
    }
  }, []);

  const refreshGraph = useCallback(async () => {
    try {
      setGraph(await api.graph());
      setGraphError(null);
    } catch (err) {
      setGraphError(errorMessage(err));
    }
  }, []);

  const refresh = useCallback(async () => {
    await Promise.all([refreshGraph(), refreshVerify()]);
    setDataVersion((v) => v + 1);
  }, [refreshGraph, refreshVerify]);

  useEffect(() => {
    let cancelled = false;
    const tick = async () => {
      if (!cancelled && document.visibilityState === "visible") await refreshVerify();
    };
    const initial = window.setTimeout(() => void refresh(), 0);
    const timer = window.setInterval(tick, VERIFY_POLL_MS);
    return () => {
      cancelled = true;
      window.clearTimeout(initial);
      window.clearInterval(timer);
    };
  }, [refresh, refreshVerify]);

  const addChat = useCallback((message: ChatMessage) => setChat((prev) => [...prev, message]), []);

  const openDrawer = useCallback((target: DrawerTarget) => setDrawer(target), []);
  const closeDrawer = useCallback(() => setDrawer(null), []);
  const viewInGraph = useCallback(
    (nodeId: string) => {
      setFocusNodeId(nodeId);
      setTab("graph");
    },
    [setTab],
  );

  const openRollback = useCallback((sourceId: string) => setRollbackTarget(sourceId), []);
  const closeRollback = useCallback(() => setRollbackTarget(null), []);

  const applyRollback = useCallback(
    async (sourceId: string): Promise<RollbackDiff | null> => {
      try {
        const diff = await api.rollback(sourceId, false);
        setRollbackHistory((prev) => [diff, ...prev]);
        setRebuiltFacts((prev) => {
          const next = new Set(prev);
          diff.rebuilt_facts.forEach((id) => next.add(id));
          diff.revoked_facts.forEach((id) => next.delete(id));
          return next;
        });
        notify(
          "success",
          `Rolled back ${diff.source_id} in ${diff.latency_ms.toFixed(1)} ms: ` +
            `${diff.revoked_facts.length} revoked, ${diff.rebuilt_facts.length} rebuilt, ` +
            `${diff.flagged_actions.length} action${diff.flagged_actions.length === 1 ? "" : "s"} flagged`,
        );
        await refresh();
        return diff;
      } catch (err) {
        notify("error", errorMessage(err));
        return null;
      }
    },
    [notify, refresh],
  );

  const addSnapshot = useCallback(
    (snapshot: SnapshotInfo) => setSnapshots((prev) => [snapshot, ...prev]),
    [],
  );

  /** Forget session-only rollback state once the backend history no longer matches it. */
  const clearRollbackState = useCallback(() => {
    setRebuiltFacts(new Set());
    setRollbackHistory([]);
  }, []);

  const resetDemo = useCallback(async () => {
    try {
      await api.resetDemo();
      clearRollbackState();
      setChat([]);
      setSnapshots([]);
      setDrawer(null);
      setLastBlameLatency(null);
      notify("success", "Workspace reset to clean baseline");
      await refresh();
    } catch (err) {
      const unavailable = err instanceof ApiError && err.unavailable;
      notify(
        "error",
        unavailable ? "Reset endpoint (POST /api/demo/reset) is not available yet" : errorMessage(err),
      );
    }
  }, [clearRollbackState, notify, refresh]);

  const value = useMemo<CockpitState>(
    () => ({
      tab,
      setTab,
      graph,
      graphError,
      verify,
      refresh,
      refreshVerify,
      dataVersion,
      rebuiltFacts,
      lastBlameLatency,
      recordBlameLatency: setLastBlameLatency,
      chat,
      addChat,
      drawer,
      openDrawer,
      closeDrawer,
      focusNodeId,
      viewInGraph,
      rollbackTarget,
      openRollback,
      closeRollback,
      rollbackHistory,
      applyRollback,
      clearRollbackState,
      snapshots,
      addSnapshot,
      resetDemo,
      toasts,
      notify,
      dismissToast,
    }),
    [
      tab,
      setTab,
      graph,
      graphError,
      verify,
      refresh,
      refreshVerify,
      dataVersion,
      rebuiltFacts,
      lastBlameLatency,
      chat,
      addChat,
      drawer,
      openDrawer,
      closeDrawer,
      focusNodeId,
      viewInGraph,
      rollbackTarget,
      openRollback,
      closeRollback,
      rollbackHistory,
      applyRollback,
      clearRollbackState,
      snapshots,
      addSnapshot,
      resetDemo,
      toasts,
      notify,
      dismissToast,
    ],
  );

  return <CockpitContext.Provider value={value}>{children}</CockpitContext.Provider>;
}
