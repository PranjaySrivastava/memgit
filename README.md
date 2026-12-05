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

**Prerequisites:** Python 3.11+ and Node.js 20.19+.

```bash
# 1. Create & activate virtual environment
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 2. Install backend dependencies
pip install -r requirements.txt

# 3. Configure environment (optional — offline fallback works without a key)
cp .env.example .env

# 4. Run Backend API (http://localhost:8000, interactive docs at /docs)
uvicorn backend.api.main:app --reload --port 8000

# 5. Run the Web Cockpit (in a second terminal; http://localhost:3000)
cd frontend
npm ci
npm run dev

# 6. Run Tests
pytest -v                       # backend, CLI, and SLA suite
cd frontend && npm test         # frontend unit tests
```

### `memgit` CLI

```bash
python -m backend.cli.main --help
python -m backend.cli.main verify                       # hash chain + Ed25519 + fingerprint
python -m backend.cli.main blame FACT-003               # provenance tree + trace latency
python -m backend.cli.main rollback SRC-002 --preview   # Git-style impact diff, no changes
python -m backend.cli.main snapshot create
```

All commands accept `--data-dir` (default: `$MEMGIT_DATA_DIR` or `data/.memgit`).

---

## Performance

The PRD targets are `blame < 100 ms` and `rollback at scale < 5 s`. Run the scale benchmark with:

```bash
python -m backend.benchmark                 # ~10k facts; exits non-zero if an SLA is missed
python -m backend.benchmark --help          # tune corpus size, --json for machine-readable output
```

The corpus mixes many sources, claims corroborated across sources, 5-hop derived chains, and agent
actions; rollbacks run against the real Ed25519-signed log. Measured on a Windows laptop:

| Corpus | blame p95 / max | Signed rollback | Rollback impact |
| :-- | :-- | :-- | :-- |
| ~9.5k facts, 201 sources | 5.5 ms / 17.9 ms | 203 ms | 1,000 revoked · 520 rebuilt · 344 actions flagged |
| ~47k facts, 1,001 sources | 19.0 ms / 23.6 ms | 1.87 s | 5,000 revoked · 2,520 rebuilt · 1,677 actions flagged |

`tests/test_scale_sla.py` runs a ~1k-fact version of the benchmark in CI.

---

## Documentation
- [Product Requirements (PRD)](docs/PRD.md)
- [Technical Requirements (TRD)](docs/TRD.md)
- [AI Context (brain.md)](docs/brain.md)
- [App Flow](docs/AppFlow.md)
- [UI/UX Design Brief](docs/UI_UX_design_brief.md)
- [Teamwork & Roles](docs/teamwork.md)
- [Implementation Plan](docs/implementationplan.md)
