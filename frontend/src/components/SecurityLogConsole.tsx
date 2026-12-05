"use client";

import { Archive, Bug, KeyRound, RotateCcw, ScrollText } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { api, ApiError, errorMessage, type LogEntry } from "@/lib/api";
import { shortHash } from "@/lib/graph";

import { useCockpit } from "./CockpitProvider";
import { Badge, Button, Card, Empty, EndpointNotice } from "./ui";

type LogState = { kind: "loading" } | { kind: "ok"; entries: LogEntry[] } | { kind: "error"; message: string };

const OP_TONE: Record<string, "verified" | "poisoned" | "rebuilt" | "accent" | "derived" | "muted"> = {
  ADD_SOURCE: "verified",
  ADD_FACT: "verified",
  ROLLBACK: "poisoned",
  AGENT_ACTION: "accent",
  SNAPSHOT: "derived",
};

function unavailableMessage(err: unknown, route: string): string {
  return err instanceof ApiError && err.unavailable
    ? `${route} is not available on the backend yet.`
    : errorMessage(err);
}

export function SecurityLogConsole() {
  const { verify, refresh, refreshVerify, dataVersion, snapshots, addSnapshot, notify, clearRollbackState } =
    useCockpit();
  const [log, setLog] = useState<LogState>({ kind: "loading" });
  const [reloadKey, setReloadKey] = useState(0);
  const [busy, setBusy] = useState<"snapshot" | "restore" | "tamper" | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .log(200)
      .then((entries) => !cancelled && setLog({ kind: "ok", entries }))
      .catch((err) => !cancelled && setLog({ kind: "error", message: unavailableMessage(err, "GET /api/log") }));
    return () => {
      cancelled = true;
    };
  }, [dataVersion, reloadKey]);

  const brokenSeq = verify.kind === "ok" && !verify.result.valid ? verify.result.broken_seq : null;
  const keyIds = useMemo(
    () => (log.kind === "ok" ? [...new Set(log.entries.map((e) => e.key_id))] : []),
    [log],
  );

  const run = async (kind: "snapshot" | "restore" | "tamper") => {
    setBusy(kind);
    try {
      if (kind === "snapshot") {
        const snap = await api.createSnapshot();
        addSnapshot(snap);
        notify("success", `Created verified snapshot ${snap.snapshot_id}`);
        await refresh();
      } else if (kind === "restore") {
        const res = await api.restoreSnapshot();
        // The restored history may predate session rollbacks, so their rebuilt/history state is stale.
        clearRollbackState();
        notify("success", `Restored ${res.snapshot_id}: chain verified`);
        await refresh();
      } else {
        await api.simulateTamper();
        const result = await refreshVerify();
        setReloadKey((k) => k + 1);
        if (result && !result.valid) notify("error", `TAMPER DETECTED at seq #${result.broken_seq}`);
      }
    } catch (err) {
      const route =
        kind === "snapshot"
          ? "POST /api/snapshot"
          : kind === "restore"
            ? "POST /api/snapshot/restore"
            : "POST /api/demo/tamper";
      notify("error", unavailableMessage(err, route));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="grid gap-4 xl:grid-cols-[1fr_22rem]">
      <Card
        title="memory_log.jsonl"
        icon={<ScrollText className="h-4 w-4 text-accent" aria-hidden />}
        actions={
          <span className="font-mono text-xs text-secondary">
            {log.kind === "ok" ? `${log.entries.length} entries` : ""}
          </span>
        }
      >
        {brokenSeq !== null && verify.kind === "ok" && (
          <div role="alert" className="mb-3 rounded-md border border-poisoned/50 bg-poisoned/10 p-3 text-[13px] text-poisoned">
            <p className="font-semibold">▲ TAMPER DETECTED @ Seq #{brokenSeq}</p>
            {verify.result.error && <p className="mt-1 break-words font-mono text-xs">{verify.result.error}</p>}
          </div>
        )}
        {log.kind === "loading" && <div className="h-48 animate-pulse rounded-md bg-elevated" />}
        {log.kind === "error" && <EndpointNotice message={log.message} />}
        {log.kind === "ok" && log.entries.length === 0 && <Empty>The log is empty.</Empty>}
        {log.kind === "ok" && log.entries.length > 0 && (
          <div className="max-h-[36rem] overflow-auto">
            <table className="w-full text-left font-mono text-xs">
              <thead className="sticky top-0 bg-surface text-secondary">
                <tr className="border-b border-subtle">
                  <th className="py-2 pr-3 font-medium">Seq</th>
                  <th className="py-2 pr-3 font-medium">Op</th>
                  <th className="py-2 pr-3 font-medium">Payload</th>
                  <th className="py-2 pr-3 font-medium">Entry hash</th>
                  <th className="py-2 pr-3 font-medium">Prev hash</th>
                  <th className="py-2 font-medium">Time</th>
                </tr>
              </thead>
              <tbody>
                {[...log.entries].reverse().map((e) => {
                  const broken = brokenSeq !== null && e.seq === brokenSeq;
                  return (
                    <tr
                      key={e.seq}
                      className={`border-b border-subtle/60 ${broken ? "animate-pulse bg-poisoned/15 text-poisoned" : ""}`}
                    >
                      <td className="py-1.5 pr-3">#{e.seq}</td>
                      <td className="py-1.5 pr-3">
                        <Badge tone={OP_TONE[e.op] ?? "muted"} mono>
                          {e.op}
                        </Badge>
                      </td>
                      <td className="max-w-[18rem] truncate py-1.5 pr-3 text-secondary" title={JSON.stringify(e.payload)}>
                        {JSON.stringify(e.payload)}
                      </td>
                      <td className="py-1.5 pr-3" title={e.entry_hash}>
                        {shortHash(e.entry_hash)}
                      </td>
                      <td className="py-1.5 pr-3 text-muted" title={e.prev_hash}>
                        {shortHash(e.prev_hash)}
                      </td>
                      <td className="whitespace-nowrap py-1.5 text-muted">
                        {new Date(e.timestamp).toLocaleTimeString()}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <div className="space-y-4">
        <Card title="Tamper Simulator" icon={<Bug className="h-4 w-4 text-poisoned" aria-hidden />}>
          <p className="mb-3 text-xs text-secondary">
            Flips one character in a past log entry. Verification must pinpoint the broken sequence.
          </p>
          <Button variant="danger" className="w-full" loading={busy === "tamper"} disabled={busy !== null} onClick={() => run("tamper")}>
            Simulate 1-Char Tamper
          </Button>
        </Card>

        <Card title="Snapshots" icon={<Archive className="h-4 w-4 text-accent" aria-hidden />}>
          <div className="flex gap-2">
            <Button variant="primary" className="flex-1" loading={busy === "snapshot"} disabled={busy !== null} onClick={() => run("snapshot")}>
              Create Snapshot
            </Button>
            <Button className="flex-1" loading={busy === "restore"} disabled={busy !== null} onClick={() => run("restore")}>
              <RotateCcw className="h-3.5 w-3.5" aria-hidden /> Restore Latest
            </Button>
          </div>
          {snapshots.length > 0 ? (
            <ul className="mt-3 space-y-2">
              {snapshots.map((s) => (
                <li key={s.snapshot_id} className="rounded-md border border-subtle bg-canvas p-2 font-mono text-xs">
                  <p className="flex justify-between">
                    <span className="font-semibold text-verified">{s.snapshot_id}</span>
                    <span className="text-muted">seq {s.seq}</span>
                  </p>
                  <p className="mt-0.5 text-muted" title={s.manifest_hash}>
                    sha256 {shortHash(s.manifest_hash)}
                  </p>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-xs text-muted">No snapshots created this session.</p>
          )}
        </Card>

        <Card title="Key Registry" icon={<KeyRound className="h-4 w-4 text-accent" aria-hidden />}>
          {keyIds.length === 0 ? (
            <p className="text-xs text-muted">No signing keys used yet.</p>
          ) : (
            <ul className="flex flex-wrap gap-1.5">
              {keyIds.map((k) => (
                <li key={k}>
                  <Badge tone="verified" mono>
                    {k} · Ed25519
                  </Badge>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}
