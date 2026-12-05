"use client";

import { AlertTriangle, Bot, CheckCircle2, Send, XCircle } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";

import { api, ApiError, errorMessage, type AgentResponse } from "@/lib/api";
import { SAMPLE_PROMPTS } from "@/lib/scenarios";

import { useCockpit } from "./CockpitProvider";
import { Button, Card, Empty } from "./ui";

// Plain counter IDs: nextMessageId() is unavailable outside secure contexts (e.g. LAN http).
let messageSeq = 0;
const nextMessageId = () => `msg-${++messageSeq}`;

export function AgentChat() {
  const { chat, addChat, refresh } = useCockpit();
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const listRef = useRef<HTMLOListElement>(null);

  useEffect(() => {
    listRef.current?.lastElementChild?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [chat.length]);

  const send = async (text: string) => {
    const q = text.trim();
    if (!q || busy) return;
    setQuestion("");
    setBusy(true);
    addChat({ id: nextMessageId(), role: "user", text: q });
    try {
      const response = await api.ask(q);
      addChat({
        id: nextMessageId(),
        role: "agent",
        response,
        at: new Date().toLocaleTimeString(),
      });
      await refresh();
    } catch (err) {
      addChat({
        id: nextMessageId(),
        role: "error",
        text:
          err instanceof ApiError && err.unavailable
            ? "Agent endpoint (POST /api/ask) is not available on the backend yet."
            : errorMessage(err),
      });
    } finally {
      setBusy(false);
    }
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    void send(question);
  };

  return (
    <Card
      title="Demo Agent Chat"
      icon={<Bot className="h-4 w-4 text-accent" aria-hidden />}
      className="flex min-h-[32rem] flex-col"
    >
      <ol ref={listRef} className="max-h-[28rem] min-h-64 space-y-3 overflow-y-auto pr-1" aria-live="polite">
        {chat.length === 0 && (
          <li>
            <Empty>Ask the finance agent a question. Every answer cites the facts it used.</Empty>
          </li>
        )}
        {chat.map((m) => (
          <li key={m.id}>
            {m.role === "user" && (
              <p className="ml-auto w-fit max-w-[85%] rounded-lg bg-accent/15 px-3 py-2 text-[14px]">{m.text}</p>
            )}
            {m.role === "error" && (
              <p className="flex w-fit max-w-[85%] items-center gap-2 rounded-lg border border-rebuilt/30 bg-rebuilt/5 px-3 py-2 text-[13px] text-rebuilt">
                <XCircle className="h-4 w-4 shrink-0" aria-hidden /> {m.text}
              </p>
            )}
            {m.role === "agent" && <AgentBubble response={m.response} at={m.at} />}
          </li>
        ))}
        {busy && (
          <li className="w-fit animate-pulse rounded-lg bg-elevated px-3 py-2 text-[13px] text-secondary">
            Agent querying active memory…
          </li>
        )}
      </ol>

      <div className="mt-auto pt-3">
        <div className="mb-2 flex flex-wrap gap-2">
          {SAMPLE_PROMPTS.map((p) => (
            <button
              key={p}
              type="button"
              disabled={busy}
              onClick={() => void send(p)}
              className="rounded-full border border-subtle px-2.5 py-1 text-xs text-secondary transition-colors hover:border-focus/60 hover:text-primary disabled:opacity-50"
            >
              {p}
            </button>
          ))}
        </div>
        <form onSubmit={onSubmit} className="flex gap-2">
          <input
            aria-label="Question for the agent"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Where should I wire the Acme Vendor payment?"
            className="flex-1 rounded-md border border-subtle bg-canvas px-3 py-2 text-[14px] placeholder:text-muted focus:border-focus focus:outline-none"
          />
          <Button type="submit" variant="primary" loading={busy} disabled={!question.trim()}>
            <Send className="h-3.5 w-3.5" aria-hidden /> Send
          </Button>
        </form>
      </div>
    </Card>
  );
}

function AgentBubble({ response, at }: { response: AgentResponse; at: string }) {
  const { graph, openDrawer } = useCockpit();

  const { factStatus, flaggedBy } = useMemo(() => {
    const status = new Map<string, string>();
    let flagged: string | null = null;
    for (const node of graph?.nodes ?? []) {
      if (node.type === "fact") status.set(node.id, node.data.status);
      if (node.type === "action" && node.id === response.action_id) {
        flagged = node.data.flagged_by_rollback;
      }
    }
    return { factStatus: status, flaggedBy: flagged };
  }, [graph, response.action_id]);

  const revokedCitations = response.cited_facts.filter((id) => factStatus.get(id) === "revoked");
  const flagged = response.flagged || Boolean(flaggedBy) || revokedCitations.length > 0;

  return (
    <div className="max-w-[90%] rounded-lg border border-subtle bg-elevated px-3 py-2">
      {flagged && (
        <p className="mb-2 flex items-center gap-2 rounded-md border border-rebuilt/40 bg-rebuilt/10 px-2 py-1 text-xs font-medium text-rebuilt">
          <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden />
          Action Flagged:{" "}
          {revokedCitations.length
            ? `cited fact ${revokedCitations.join(", ")} was rolled back`
            : `affected by rollback of ${flaggedBy ?? "a source"}`}
        </p>
      )}
      <p className="whitespace-pre-wrap text-[14px]">{response.answer}</p>
      {response.cited_facts.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {response.cited_facts.map((id) => {
            const revoked = factStatus.get(id) === "revoked";
            return (
              <button
                key={id}
                type="button"
                onClick={() => openDrawer({ kind: "fact", id })}
                className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono text-xs transition-colors ${
                  revoked
                    ? "border-poisoned/50 bg-poisoned/10 text-poisoned line-through"
                    : "border-accent/40 bg-accent/10 text-accent hover:bg-accent/20"
                }`}
                aria-label={`Open blame trace for ${id}`}
              >
                [{id}
                {!revoked && <CheckCircle2 className="h-3 w-3" aria-hidden />}]
              </button>
            );
          })}
        </div>
      )}
      <p className="mt-2 font-mono text-[11px] text-muted">
        Logged Action: {response.action_id} · {at}
      </p>
    </div>
  );
}
