/**
 * Typed client for the MemGit FastAPI backend (`backend/api/`).
 * Types mirror `backend/api/schemas.py` and the route handlers.
 */

export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"
).replace(/\/+$/, "");

export type SourceType = "document" | "email" | "web";
export type FactStatus = "active" | "revoked";
export type SourceStatus = "active" | "rolled_back" | "blocked";

export interface VerifyResult {
  valid: boolean;
  checked: number;
  broken_seq: number | null;
  error: string | null;
}

export interface BlameStep {
  node_id: string;
  node_type: "source" | "fact" | "derived_fact";
  label: string;
  text_span: string | null;
  extractor_version: string | null;
  signature_valid: boolean;
}

export interface BlameTrace {
  fact_id: string;
  status: "active" | "revoked" | "untraceable";
  chain: BlameStep[];
  latency_ms: number;
}

export interface RollbackDiff {
  source_id: string;
  preview: boolean;
  revoked_facts: string[];
  rebuilt_facts: string[];
  flagged_actions: string[];
  latency_ms: number;
}

export interface IngestReport {
  source_id: string | null;
  uri: string;
  status: "ingested" | "blocked";
  facts_added: number;
  facts_quarantined?: number;
  blocked_reason: string | null;
  extractor_version: string;
  latency_ms: number;
}

export interface QuarantinedFact {
  id: string;
  claim: string;
  entity: string | null;
  text_span: string;
  created_at: string;
  source_id: string;
  uri: string;
  source_type: string;
}

export interface AgentResponse {
  action_id: string;
  question: string;
  answer: string;
  cited_facts: string[];
  flagged: boolean;
}

export interface SourceNodeData {
  label: string;
  source_type: string;
  trusted: boolean;
  status: string;
  created_at: string;
}

export interface FactNodeData {
  label: string;
  entity: string | null;
  extractor_version: string;
  text_span: string;
  status: string;
  created_at: string;
}

export interface ActionNodeData {
  label: string;
  response: string;
  flagged_by_rollback: string | null;
  created_at: string;
}

export type GraphNode =
  | { id: string; type: "source"; data: SourceNodeData }
  | { id: string; type: "fact"; data: FactNodeData }
  | { id: string; type: "action"; data: ActionNodeData };

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  data: { status: string; source_id?: string };
}

export interface ProvenanceGraph {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface Fact {
  id: string;
  claim: string;
  entity: string | null;
  extractor_version: string;
  text_span: string;
  span_start: number;
  span_end: number;
  status: FactStatus;
  created_at: string;
  source_ids: string[];
}

export interface LogEntry {
  seq: number;
  timestamp: string;
  op: string;
  payload: Record<string, unknown>;
  prev_hash: string;
  key_id: string;
  entry_hash: string;
  signature: string;
}

export interface SnapshotInfo {
  snapshot_id: string;
  seq: number;
  created_at: string;
  files: string[];
  manifest_hash: string;
}

export interface RestoreResult {
  snapshot_id: string;
  seq: number;
  restored_files: string[];
  status: string;
}

/** Raised for any non-2xx response or network failure. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly path: string,
    readonly routeMissing = false,
  ) {
    super(message);
    this.name = "ApiError";
  }

  /** True when the backend does not expose this route yet (as opposed to e.g. an unknown ID). */
  get unavailable(): boolean {
    return this.routeMissing;
  }

  /** True when the backend could not be reached at all. */
  get offline(): boolean {
    return this.status === 0;
  }
}

function detailOf(body: unknown): string | null {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    return typeof detail === "string" ? detail : JSON.stringify(detail);
  }
  return null;
}

/** FastAPI's generic bodies for an unregistered path or method. */
const GENERIC_ROUTE_DETAILS = new Set(["Not Found", "Method Not Allowed"]);

function isRouteMissing(status: number, detail: string | null): boolean {
  if (status === 405 || status === 501) return true;
  return status === 404 && (detail === null || GENERIC_ROUTE_DETAILS.has(detail));
}

export async function request<T>(
  path: string,
  init: { method?: "GET" | "POST"; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method: init.method ?? "GET",
      headers: init.body === undefined ? undefined : { "Content-Type": "application/json" },
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
      signal: init.signal,
      cache: "no-store",
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new ApiError(`Cannot reach MemGit API at ${API_BASE_URL}`, 0, path);
  }

  const text = await response.text();
  let body: unknown = null;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = text;
    }
  }

  if (!response.ok) {
    const detail = detailOf(body);
    const routeMissing = isRouteMissing(response.status, detail);
    const message = routeMissing
      ? `Endpoint ${path.split("?")[0]} is not available on the backend yet`
      : (detail ?? `Request to ${path} failed (${response.status})`);
    throw new ApiError(message, response.status, path, routeMissing);
  }
  return body as T;
}

/** Accept either a bare array or an object wrapping it (e.g. `{entries: [...]}`). */
export function unwrapList<T>(body: unknown, keys: string[]): T[] {
  if (Array.isArray(body)) return body as T[];
  if (body && typeof body === "object") {
    for (const key of keys) {
      const value = (body as Record<string, unknown>)[key];
      if (Array.isArray(value)) return value as T[];
    }
  }
  return [];
}

export const api = {
  health: () => request<{ status: string }>("/api/health"),
  graph: () => request<ProvenanceGraph>("/api/graph"),
  facts: (status?: FactStatus) =>
    request<Fact[]>(status ? `/api/facts?status=${encodeURIComponent(status)}` : "/api/facts"),
  blame: (factId: string) => request<BlameTrace>(`/api/blame/${encodeURIComponent(factId)}`),
  rollback: (sourceId: string, preview: boolean) =>
    request<RollbackDiff>("/api/rollback", {
      method: "POST",
      body: { source_id: sourceId, preview },
    }),
  ingest: (uri: string, content: string, sourceType: SourceType) =>
    request<IngestReport>("/api/ingest", {
      method: "POST",
      body: { uri, content, source_type: sourceType },
    }),
  quarantine: () => request<QuarantinedFact[]>("/api/quarantine"),
  approveQuarantine: (factId: string) =>
    request<{ fact_id: string; status: string }>(`/api/quarantine/${encodeURIComponent(factId)}/approve`, {
      method: "POST",
    }),
  rejectQuarantine: (factId: string) =>
    request<{ fact_id: string; status: string }>(`/api/quarantine/${encodeURIComponent(factId)}/reject`, {
      method: "POST",
    }),
  ask: (question: string) =>
    request<AgentResponse>("/api/ask", { method: "POST", body: { question } }),
  verify: () => request<VerifyResult>("/api/verify"),
  log: async (limit = 200) =>
    unwrapList<LogEntry>(await request<unknown>(`/api/log?limit=${limit}`), [
      "entries",
      "items",
      "log",
    ]),
  createSnapshot: () => request<SnapshotInfo>("/api/snapshot", { method: "POST" }),
  restoreSnapshot: (snapshotId?: string) =>
    request<RestoreResult>("/api/snapshot/restore", {
      method: "POST",
      body: snapshotId ? { snapshot_id: snapshotId } : {},
    }),
  simulateTamper: () => request<unknown>("/api/demo/tamper", { method: "POST" }),
  resetDemo: () => request<unknown>("/api/demo/reset", { method: "POST" }),
};

export function errorMessage(err: unknown): string {
  if (err instanceof Error) return err.message;
  return String(err);
}
