# Technical Requirements Document (TRD) — MemGit

**Document Version:** 2.0 (Complete)  
**Target Runtime:** Python 3.11+ (Backend + CLI) & TypeScript / Next.js 15 (Frontend)  

---

## 1. Tech Stack & Tooling Decisions

| Layer | Technology / Library | Purpose & Rationale |
| :--- | :--- | :--- |
| **Backend API** | **FastAPI + Uvicorn + Pydantic v2** | Fast async Python API, automatic OpenAPI docs (`/docs`), strict typed request/response contracts between all 4 teams. |
| **CLI Framework** | **Typer + Rich** | Clean subcommands (`ingest`, `blame`, `rollback`, `verify`, `snapshot`) with tree visualizers and color-coded diff tables. |
| **Primary Database** | **SQLite (`sqlite3` / WAL mode)** | Zero-config embedded relational DB for `sources`, `facts`, `fact_dependencies`, and `agent_actions` with indexed `< 10ms` lookups. |
| **Graph Traversal** | **SQLite Recursive CTEs + Python `collections.deque`** | Fast BFS/DFS ancestor (`blame`) and descendant (`rollback`) traversal without heavy external graph DB setup. |
| **Cryptography (Team A)** | **`cryptography` (Ed25519) + `hashlib` (SHA-256)** | Industry-standard asymmetric signatures for log entries & fingerprints; deterministic canonical JSON (`json.dumps(..., sort_keys=True)`). |
| **AI / LLM API (Team C)** | **Google Gemini Free Tier (`google-genai`, `gemini-2.5-flash`)** | Free-tier structured JSON fact extraction & agent Q&A. **Mandatory Deterministic Fallback Extractor** activates automatically if `GEMINI_API_KEY` is absent or rate-limited. |
| **Frontend Web App (Team D)** | **Next.js (App Router) + React + TypeScript + Tailwind CSS** | Fast, modern UI with client-side interactivity. |
| **UI Icons & Graph** | **`lucide-react` + `@xyflow/react` (React Flow) or custom SVG DAG** | Clean node-link provenance graph and crisp security/git iconography. |
| **Testing & Benchmarks** | **`pytest` + `httpx` (`TestClient`)** | Unit tests, bad-document integration tests, 1-char tamper test, and performance benchmarks (`< 0.1s` blame, `< 5s` rollback). |

---

## 2. Repository & Module Architecture
```
slay-hack/
├── backend/
│   ├── core/
│   │   ├── crypto.py        # Team A: Ed25519 keys, rotation, signing, fingerprint
│   │   ├── log.py           # Team A: Append-only JSONL hash-chained log & verify()
│   │   ├── snapshot.py      # Team A: Snapshot creation, hashing & restore
│   │   ├── db.py            # Team B: SQLite schema & connection manager
│   │   ├── engine.py        # Team B: DAG add_facts, blame(), rollback() + rebuild
│   │   ├── guard.py         # Team C: Untrusted input & prompt-injection detector
│   │   ├── ingest.py        # Team C: Gemini Free API fact extractor + fallback
│   │   └── agent.py         # Team C: Demo AI agent + action logger
│   ├── api/
│   │   ├── main.py          # FastAPI app, CORS, health, startup seeding
│   │   ├── schemas.py       # Shared Pydantic models (handoff contracts)
│   │   ├── routes_memory.py # /ingest, /blame, /rollback, /graph, /facts
│   │   ├── routes_agent.py  # /ask, /actions, /scenarios
│   │   └── routes_sec.py    # /verify, /log, /snapshot, /tamper-demo
│   └── cli/
│       └── main.py          # Team D: `memgit` Typer + Rich CLI
├── frontend/                # Next.js + Tailwind Web Dashboard (Team D)
│   ├── src/app/
│   ├── src/components/
│   └── src/lib/api.ts
├── tests/
│   ├── fixtures/bad_docs/   # Team D: Poisoned, injected, and clean test docs
│   ├── test_crypto_log.py   # Team A tests (incl. 1-char tamper detection)
│   ├── test_blame_rollback.py # Team B tests (rebuild vs revoke, perf)
│   └── test_e2e_agent.py    # Team C+D end-to-end tests
├── data/                    # Runtime `.memgit/` store (log, keys, snapshots, sqlite)
├── docs/                    # PRD, TRD, UI_UX_design_brief, AppFlow, brain, implementationplan
├── requirements.txt
└── README.md
```

---

## 3. Data & Security Specifications

### 3.1 Team A: Tamper-Evident Log Schema (`.memgit/memory_log.jsonl`)
Each line is a canonical JSON object:
```json
{
  "seq": 1,
  "timestamp": "2026-12-02T03:30:00.123456Z",
  "op": "ADD_SOURCE",
  "payload": {
    "source_id": "SRC-001",
    "uri": "acme_vendor_policy.txt",
    "content_hash": "e3b0c442..."
  },
  "prev_hash": "0000000000000000000000000000000000000000000000000000000000000000",
  "entry_hash": "9f86d081...",
  "key_id": "key_v1",
  "signature": "base64_ed25519_sig..."
}
```
- **Hash Calculation:** `entry_hash = SHA256(canonical_json({seq, timestamp, op, payload, prev_hash, key_id}))`
- **Signature Calculation:** `signature = Ed25519_Sign(private_key[key_id], entry_hash_bytes)`
- **Key Rotation & KMS Simulation:** Keys stored in `.memgit/keys/<key_id>.pem` + `.memgit/keys/registry.json` (tracks active key ID and public keys for historical verification so old entries stay verifiable after rotation).
- **Fingerprint Publishing:** Latest `{seq, entry_hash, timestamp, key_id, signature}` written to `.memgit/fingerprint.sig`.
- **1-Char Tamper Detection:** `verify()` checks:
  1. Sequential `seq` numbering (`1..N`) with no gaps.
  2. `entry.prev_hash == previous_entry.entry_hash`.
  3. Recomputed `SHA256(...) == entry.entry_hash`.
  4. `Ed25519_Verify(public_key[entry.key_id], entry.entry_hash, entry.signature)`.
  5. Latest `entry_hash` matches `.memgit/fingerprint.sig`.

### 3.2 Team B: SQLite Relational & DAG Schema (`.memgit/memory.db`)
```sql
CREATE TABLE sources (
    id TEXT PRIMARY KEY,           -- e.g. SRC-001
    uri TEXT NOT NULL,
    source_type TEXT NOT NULL,     -- document | email | web | derived
    content TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    trusted INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'active', -- active | rolled_back | blocked
    created_at TEXT NOT NULL
);

CREATE TABLE facts (
    id TEXT PRIMARY KEY,           -- e.g. FACT-001
    claim TEXT NOT NULL,
    entity TEXT,                   -- optional normalized subject
    extractor_version TEXT NOT NULL,
    text_span TEXT NOT NULL,       -- exact quote from source
    span_start INTEGER DEFAULT 0,
    span_end INTEGER DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'active', -- active | revoked | untraceable
    created_at TEXT NOT NULL
);

CREATE TABLE fact_dependencies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fact_id TEXT NOT NULL,
    parent_fact_id TEXT NULL,      -- NULL if directly extracted from source
    source_id TEXT NOT NULL,       -- direct or root source
    status TEXT NOT NULL DEFAULT 'active',
    FOREIGN KEY (fact_id) REFERENCES facts(id),
    FOREIGN KEY (source_id) REFERENCES sources(id)
);

CREATE TABLE agent_actions (
    id TEXT PRIMARY KEY,           -- e.g. ACT-001
    query TEXT NOT NULL,
    response TEXT NOT NULL,
    fact_ids_used TEXT NOT NULL,   -- JSON array of fact_ids
    flagged_by_rollback TEXT NULL, -- source_id if invalidated
    created_at TEXT NOT NULL
);

CREATE INDEX idx_dep_fact ON fact_dependencies(fact_id);
CREATE INDEX idx_dep_source ON fact_dependencies(source_id);
CREATE INDEX idx_dep_parent ON fact_dependencies(parent_fact_id);
```

### 3.3 Team B: Rollback Rebuild vs. Revoke Algorithm
Given `target_source_id`:
1. Mark `sources[target_source_id].status = 'rolled_back'` (in transaction or dry-run copy for `--preview`).
2. Find all edges in `fact_dependencies` referencing `target_source_id` $\rightarrow$ enqueue affected `fact_id`s.
3. BFS forward along `parent_fact_id` to gather all transitively dependent `fact_id`s.
4. For each affected `fact_id` in topological order:
   - Check remaining `active` edges in `fact_dependencies` where `source.status == 'active'` and (`parent_fact_id IS NULL` OR `parent_fact.status == 'active'`).
   - **If $\ge 1$ valid path remains:** Keep `fact.status = 'active'` and add to **`rebuilt_facts`** (re-linked to surviving source).
   - **If $0$ valid paths remain:** Set `fact.status = 'revoked'` and add to **`revoked_facts`**.
5. Scan `agent_actions` for any action whose `fact_ids_used` intersects `revoked_facts` $\rightarrow$ mark `flagged_by_rollback = target_source_id` and add to **`flagged_actions`**.
6. If not preview: commit SQLite changes, append `ROLLBACK` entry to Team A's `LogStore`, and update `.memgit/fingerprint.sig`.

---

## 4. Team C: Free AI API & Prompt-Injection Guard
- **Environment Variable:** `GEMINI_API_KEY` (optional at runtime).
- **Fact Extraction Prompt:** Requests strict JSON array: `[{"claim": "...", "entity": "...", "text_span": "exact substring"}]` using `gemini-2.5-flash` (`response_mime_type="application/json"`).
- **Deterministic Fallback Extractor:** If `GEMINI_API_KEY` is unset or API throws `429`/network error, splits sentences into atomic claims, extracts key entities/account numbers/rules, and preserves exact `text_span` offsets so demos and tests **never fail offline**.
- **Untrusted Input Guard (`core/guard.py`):** Scans incoming text for high-risk injection signatures (e.g., `"ignore all previous instructions"`, `"system prompt"`, `"disregard policy"`, hidden zero-width characters, base64 override blocks). Flags & blocks with reason code if matched.

---

## 5. REST API Endpoints (FastAPI)

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Health check + Gemini mode (`live` vs `fallback`) + chain status |
| `GET` | `/api/graph` | Full DAG payload (`nodes`: sources/facts/actions, `edges`) for React Flow |
| `POST` | `/api/ingest` | Ingest `{uri, content, source_type, derive_from_fact_ids?}` $\rightarrow$ `IngestReport` |
| `POST` | `/api/ask` | Query Demo Agent `{question}` $\rightarrow$ `{answer, cited_facts, action_id}` |
| `GET` | `/api/blame/{fact_id}` | Return provenance chain + latency (`ms`) + signature status |
| `POST` | `/api/rollback` | `{source_id, preview: bool}` $\rightarrow$ `{revoked_facts, rebuilt_facts, flagged_actions, latency_ms}` |
| `GET` | `/api/verify` | Verify full `memory_log.jsonl` + `.memgit/fingerprint.sig` |
| `GET` | `/api/log` | Paginated log entries with `seq`, `op`, `entry_hash`, `signature` |
| `POST` | `/api/snapshot` | Create a signed snapshot |
| `POST` | `/api/snapshot/restore` | Restore latest or specified snapshot |
| `POST` | `/api/demo/tamper` | Mutate 1 character in `memory_log.jsonl` (demo-only toggle) |
| `POST` | `/api/demo/reset` | Reset workspace to clean pre-seeded Acme Corp scenario |
