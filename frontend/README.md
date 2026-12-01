# MemGit Frontend (Team D)

This folder holds the **Next.js + Tailwind CSS + React Flow** Web Cockpit defined in `docs/UI_UX_design_brief.md` and `docs/AppFlow.md`.

## Planned Structure
- `src/app/` — Next.js App Router pages & layout (`Inter` + `JetBrains Mono`)
- `src/components/` — `IngestionLab`, `AgentChat`, `ProvenanceGraph`, `BlameDrawer`, `RollbackModal`, `SecurityLogConsole`
- `src/lib/` — Typed FastAPI client (`api.ts`)

*(CI Note: `frontend-tests.yml` skips cleanly until `package.json` is initialized in this folder.)*
