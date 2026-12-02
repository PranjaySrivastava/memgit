# Teamwork.md — 4-Person Hackathon Execution Plan

**Hackathon:** SLAY HACKS 2026  
**Deadline:** Dec 8, 2026 @ 3:30 AM GMT+5:30 (6 Days)  

---

## 1. Role Assignments & Ownership

| Role | Owner | Primary Modules | Handoff Deliverable |
| :--- | :--- | :--- | :--- |
| **Team A: Storage & Security** | `@PranjaySrivastava` | `core/log.py`, `core/crypto.py`, `core/snapshot.py` | Log schema, `append()`, `verify()`, `create_snapshot()` |
| **Team B: Tracing & Rollback** | `@Aspirant200715` | `core/db.py`, `core/engine.py`, `api/routes_memory.py` | `add_source_and_facts()`, `blame()`, `rollback()` |
| **Team C: AI Ingestion & Agent** | `@Salil-IND` | `core/guard.py`, `core/ingest.py`, `core/agent.py`, `api/routes_agent.py` | `ingest_document()`, `ask_agent()`, prompt-injection guard |
| **Team D: UI, CLI & QA** | `@OfficialAbhinavSingh` | `frontend/`, `cli/main.py`, `api/routes_sec.py`, `tests/`, `docs/` | Web Dashboard, `memgit` CLI, bad-doc test suite, demo video |

---

## 2. Interface Contracts (Agreed on Day 1)
1. **Team A $\rightarrow$ Team B:** `LogStore.append(op: str, payload: dict) -> LogEntry` and `LogStore.verify() -> VerifyResult`.
2. **Team B $\rightarrow$ Team C:** `MemoryEngine.add_source_and_facts(source, facts)` and `MemoryEngine.get_active_facts(query)`.
3. **Team C $\rightarrow$ Team D:** `IngestReport(source_id, facts_added, blocked, latency_ms)`.
4. **Team D $\rightarrow$ All:** `tests/fixtures/bad_docs/` (poisoned email, contradictory policy, prompt-injection doc) available from Day 1.

---

## 3. Git & Review Rules
- **Branching:** `main` is protected; each role works on `feat/team-a-log`, `feat/team-b-graph`, `feat/team-c-ingest`, `feat/team-d-ui`.
- **Two-Team Review Rule:** Any PR touching **signing (`core/crypto.py`)** or **rollback (`core/engine.py`)** requires review from at least **2 members from different roles**.

---

## 4. 6-Day Sprint Schedule
- **Day 1 (Dec 2):** Repo setup, agree on schemas, Team D creates `bad_docs` fixtures, Team A/B/C scaffold core modules.
- **Day 2 (Dec 3):** Team A finishes hash-chain + Ed25519 signing; Team B finishes SQLite/DAG + `blame`; Team C finishes Gemini Free API ingestion + fallback.
- **Day 3 (Dec 4):** Team B finishes `rollback` (preview + rebuild); Team C connects Demo Agent; Team D builds `memgit` CLI & starts Web UI.
- **Day 4 (Dec 5):** Full-stack integration (FastAPI + React Dashboard + CLI). Run end-to-end poisoned-doc tests.
- **Day 5 (Dec 6):** Polish UI/UX, add "Simulate 1-Char Tamper" & performance benchmarks, take screenshots, record 2–4 min demo video.
- **Day 6 (Dec 7):** Final bug fixes, README & Devpost submission polish, submit before Dec 8 @ 3:30 AM GMT+5:30.
