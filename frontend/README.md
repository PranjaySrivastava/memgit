# MemGit Frontend (Team D — Web Cockpit)

**ROLE OWNER:** Team D (UI, CLI, Tests & Review)  
**DESIGN SPECS:** See `../docs/UI_UX_design_brief.md` and `../docs/AppFlow.md`

Next.js (App Router, TypeScript) + Tailwind CSS v4 + `lucide-react` + `@xyflow/react`.

## Getting Started

Requires Node.js 20.9+.

```bash
cd frontend
npm install
npm run dev        # http://localhost:3000
```

The cockpit talks to the FastAPI backend at `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`):

```bash
# from the repository root
uvicorn backend.api.main:app --reload --port 8000
```

Copy `.env.example` to `.env.local` to point at a different backend.

## The 4-Tab Cockpit

| Tab | Components | Backend routes |
| :-- | :-- | :-- |
| 1. Live Demo & Chat | `IngestionLab`, `AgentChat` | `POST /api/ingest`, `POST /api/ask` |
| 2. Provenance Graph | `ProvenanceGraph`, `BlameDrawer` | `GET /api/graph`, `GET /api/blame/{id}` |
| 3. Rollback Center | `RollbackCenter`, `RollbackDiffModal` | `POST /api/rollback` (`preview: true`, then `false`) |
| 4. Security Log | `SecurityLogConsole` | `GET /api/log`, `POST /api/snapshot`, `POST /api/snapshot/restore`, `POST /api/demo/tamper` |

`TopCommandBar` polls `GET /api/verify` for the chain-integrity pill and calls `POST /api/demo/reset`.
`MetricsStrip` is derived from the graph. Shared state lives in `CockpitProvider`; the active tab is
kept in the URL hash (`#demo`, `#graph`, `#rollback`, `#security`).

Every panel degrades gracefully: when a route is missing or the backend is down, it shows an inline
notice instead of failing. The typed client is `src/lib/api.ts`.

The **Rebuilt** metric counts facts kept alive by rollbacks performed in the current browser
session, since the backend does not persist a rebuilt status.

## Checks (same as CI)

```bash
npm run lint
npx tsc --noEmit
npm test           # Vitest unit tests for src/lib
npm run build
```

## Design Tokens

Defined in `src/app/globals.css` and exposed as Tailwind colors (`bg-canvas`, `bg-surface`,
`bg-elevated`, `border-subtle`, `text-secondary`, `text-accent`, `text-verified`, `text-poisoned`,
`text-rebuilt`, `text-derived`, `rounded-card`). Fonts: `Inter` (UI) and `JetBrains Mono`
(`font-mono`, for IDs, hashes, latency, and quotes).
