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

## Checks (same as CI)

```bash
npm run lint
npx tsc --noEmit
npm run build
```

## Design Tokens

Defined in `src/app/globals.css` and exposed as Tailwind colors (`bg-canvas`, `bg-surface`,
`bg-elevated`, `border-subtle`, `text-secondary`, `text-accent`, `text-verified`, `text-poisoned`,
`text-rebuilt`, `text-derived`, `rounded-card`). Fonts: `Inter` (UI) and `JetBrains Mono`
(`font-mono`, for IDs, hashes, latency, and quotes).
