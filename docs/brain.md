# brain.md — Master AI Context File for MemGit

> **Purpose:** Read this single file to understand the entire MemGit ("Agent Memory Version Control") project—its architecture, file map, data contracts, security invariants, and development rules—without scanning the whole repository.

---

## 1. Project Identity
- **Name:** MemGit (Agent Memory Version Control)
- **Event:** SLAY HACKS 2026 (Deadline: Dec 8, 2026 @ 3:30 AM GMT+5:30)
- **Core Idea:** "Git for AI Agent Memory." Every fact an AI agent learns is stored with its source document/email, exact text span, extractor version, dependency edges, and an Ed25519 signature inside a SHA-256 hash-chained append-only log. Users can trace any belief (`blame` in `< 0.1s`), surgically remove poisoned sources (`rollback` with rebuild-or-revoke), and detect even 1-character log tampering (`verify`).

---

## 2. Canonical Directory Map
```
slay-hack/
├── backend/
│   ├── core/
│   │   ├── crypto.py      # [Team A] Ed25519 keygen, rotation, sign/verify, .memgit/fingerprint.sig
│   │   ├── log.py         # [Team A] Append-only JSONL hash-chained log + verify()
│   │   ├── snapshot.py    # [Team A] Create/restore verified snapshots
│   │   ├── db.py          # [Team B] SQLite WAL schema (sources, facts, fact_dependencies, agent_actions)
│   │   ├── engine.py      # [Team B] MemoryEngine: add_source_and_facts(), blame(), rollback(preview)
│   │   ├── guard.py       # [Team C] Prompt-injection & untrusted input filter
│   │   ├── ingest.py      # [Team C] Gemini Free API extractor + deterministic fallback
│   │   └── agent.py       # [Team C] Demo Q&A agent using active facts + logging agent_actions
│   ├── api/
│   │   ├── main.py        # FastAPI entrypoint, CORS, startup seed (Acme Corp scenario)
│   │   ├── schemas.py     # Shared Pydantic models across Teams A/B/C/D
│   │   ├── routes_memory.py
│   │   ├── routes_agent.py
│   │   └── routes_sec.py
│   └── cli/
│       └── main.py        # [Team D] `memgit` Typer + Rich CLI
├── frontend/              # [Team D] Next.js (App Router) + Tailwind + Lucide + React Flow
│   └── src/
│       ├── app/page.tsx   # Main 4-tab cockpit
│       ├── components/    # IngestionLab, AgentChat, BlameDrawer, ProvenanceGraph, RollbackModal, SecurityLog
│       └── lib/api.ts     # Typed fetch wrappers for FastAPI
├── tests/
│   ├── fixtures/bad_docs/ # [Team D] clean_policy.txt, secondary_memo.txt, poisoned_email.eml, prompt_injection.txt
│   ├── test_crypto_log.py
│   ├── test_blame_rollback.py
│   └── test_e2e_agent.py
├── data/.memgit/          # Runtime artifacts: memory.db, memory_log.jsonl, fingerprint.sig, keys/, snapshots/
└── docs/                  # Team Overview PDF, PRD, TRD, UI_UX_design_brief, AppFlow, brain, teamwork, implementationplan
```

---

## 3. Core Handoff Contracts (Do Not Break)
1. **Team A (`LogStore`) $\rightarrow$ Team B (`MemoryEngine`):**
   - `LogStore.append(op: str, payload: dict) -> LogEntry`
   - `LogStore.verify() -> VerifyResult(valid: bool, checked: int, broken_seq: int | None, error: str | None)`
2. **Team B (`MemoryEngine`) $\rightarrow$ Team C (`ingest` & `agent`):**
   - `MemoryEngine.add_source_and_facts(source_meta, extracted_facts) -> IngestResult`
   - `MemoryEngine.get_active_facts() -> list[Fact]`
   - `MemoryEngine.blame(fact_id: str) -> BlameTrace` (must run `< 100ms`)
   - `MemoryEngine.rollback(source_id: str, preview: bool = True) -> RollbackDiff`
3. **Team C $\rightarrow$ Team D (API / UI / CLI):**
   - `IngestReport(source_id, uri, status, facts_added, blocked_reason, extractor_version, latency_ms)`

---

## 4. Critical Design Decisions & Invariants
- **Open Question 1 (Rollback: Delete vs Rebuild):** **Hybrid.** If a fact depends on a rolled-back source *and* another still-active source, **rebuild/keep** it. If it has zero remaining valid paths, **revoke** it. Always support `preview=True` before mutating.
- **Open Question 2 (Language):** **Python 3.11+** for backend/crypto/graph/AI/CLI + **TypeScript (Next.js)** for Web UI.
- **Open Question 3 (Log Fingerprint):** Written to signed local file `.memgit/fingerprint.sig` using active Ed25519 key.
- **Append-Only Rule:** NEVER edit or delete lines in `memory_log.jsonl` (except the intentional `POST /api/demo/tamper` showcase endpoint). Rollbacks append a new `ROLLBACK` entry.
- **No-Crash AI Rule:** Gemini Free API (`GEMINI_API_KEY` + `gemini-2.5-flash`) is primary, but `ingest.py` and `agent.py` MUST seamlessly fall back to deterministic local extraction/answering if no key is set or quota hits `429`.
- **Action Auditability:** We cannot undo real-world actions (like a sent payment), so `agent.py` ALWAYS records `fact_ids_used` in `agent_actions`. Rollback flags affected past actions (`flagged_by_rollback`).
- **Two-Team Review Rule:** Any change to `crypto.py` (signing) or `engine.py` (`rollback`) requires review from 2 team members across different roles.

---

## 5. Run & Test Commands (Reference)
- Backend API: `uvicorn backend.api.main:app --reload --port 8000`
- Frontend UI: `cd frontend && npm run dev` (runs on `http://localhost:3000`, talks to `:8000`)
- CLI: `python -m backend.cli.main --help`
- Tests: `pytest -v`
