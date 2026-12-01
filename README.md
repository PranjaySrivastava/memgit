# MemGit — Agent Memory Version Control

> **"Git for AI Agent Memory."** Track cryptographic provenance for every learned fact, trace any belief to its source in `< 0.1s` (`blame`), surgically remove poisoned sources while rebuilding valid dependencies (`rollback`), and detect even 1-character log tampering (`verify`).

Built for **SLAY HACKS 2026** (Global AI Hackathon).

---

## Key Features
- **Tamper-Evident Append-Only Log (Team A):** SHA-256 hash chain + Ed25519 digital signatures, key rotation, signed log fingerprints, and snapshots.
- **Provenance Graph, `blame` & Surgical `rollback` (Team B):** Directed Acyclic Graph (DAG) tracing beliefs to exact source text spans in `< 100ms`, plus hybrid rollback (revokes isolated poisoned facts, rebuilds facts supported by other valid sources, and flags affected past agent actions).
- **AI Ingestion & Guardrails (Team C):** Powered by Google Gemini Free Tier (`gemini-2.5-flash`) with an automatic deterministic offline fallback and prompt-injection filter.
- **Web Cockpit & `memgit` CLI (Team D):** 4-tab Next.js security dashboard + Rich-formatted terminal CLI + bad-document test suite.

---

## Project Structure

```
slay-hack/
├── backend/
│   ├── core/          # Crypto, log, snapshots, SQLite DAG engine, guard, ingestion, agent
│   ├── api/           # FastAPI REST endpoints & shared Pydantic schemas
│   └── cli/           # Typer + Rich `memgit` CLI
├── frontend/          # Next.js + Tailwind + React Flow web cockpit
├── tests/             # Pytest suite + bad_docs fixtures
├── data/.memgit/      # Local keys, snapshots, memory.db, memory_log.jsonl (gitignored)
├── docs/              # PRD, TRD, UI/UX brief, AppFlow, brain.md, teamwork, implementationplan
└── .github/           # CI/CD workflows, Dependabot, CODEOWNERS, PR/Issue templates
```

---

## Quick Start

```bash
# 1. Create & activate virtual environment
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 2. Install backend dependencies
pip install -r requirements.txt

# 3. Configure environment (optional — offline fallback works without a key)
cp .env.example .env

# 4. Run Backend API
uvicorn backend.api.main:app --reload --port 8000

# 5. Run Tests
pytest -v
```

---

## Documentation
- [Product Requirements (PRD)](docs/PRD.md)
- [Technical Requirements (TRD)](docs/TRD.md)
- [AI Context (brain.md)](docs/brain.md)
- [App Flow](docs/AppFlow.md)
- [UI/UX Design Brief](docs/UI_UX_design_brief.md)
- [Teamwork & Roles](docs/teamwork.md)
- [Implementation Plan](docs/implementationplan.md)
