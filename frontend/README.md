# MemGit Frontend (Team D — Web Cockpit)

**ROLE OWNER:** Team D (UI, CLI, Tests & Review)  
**DESIGN SPECS:** See `../docs/UI_UX_design_brief.md` and `../docs/AppFlow.md`

---

## TODO Checklist (Phase 5)
1. **Initialize Next.js + Tailwind + Icons + Graph:**
   ```bash
   npx create-next-app@latest . --typescript --tailwind --eslint --app --src-dir
   npm install lucide-react @xyflow/react
   ```
   *(Once `package.json` is created, uncomment the `/npm` block in `../.github/dependabot.yml`.)*
2. **Design Tokens (`UI_UX_design_brief.md`):**
   - Dark canvas `#090D16`, surfaces `#111827`, elevated `#1A2234`, borders `#1F2937`
   - Verified Emerald `#10B981`, Poisoned Rose `#F43F5E`, Rebuilt Amber `#F59E0B`, Accent Cyan `#38BDF8`
   - Fonts: `Inter` (UI) + `JetBrains Mono` (IDs, hashes, latency, quotes)
3. **Build the 4-Tab Cockpit (`AppFlow.md`):**
   - `TopCommandBar` + `MetricsStrip` (`Active Facts`, `Revoked`, `Rebuilt`, `Last Blame Latency`)
   - **Tab 1 (`IngestionLab` + `AgentChat`):** 1-click sample scenario chips, Ingestion Report Card / Blocked Threat Banner, clickable `[FACT-xxx]` citation pills
   - **Tab 2 (`ProvenanceGraph` + `BlameDrawer`):** Interactive React Flow DAG + 420px right slide-over with highlighted `text_span` & signature status
   - **Tab 3 (`RollbackCenter` + `RollbackDiffModal`):** Preview Revoked / Rebuilt / Flagged Actions diff before confirming
   - **Tab 4 (`SecurityLogConsole`):** Live `memory_log.jsonl` viewer, Snapshot create/restore, and **"Simulate 1-Char Tamper"** button
4. **Typed API Client (`src/lib/api.ts`):** Connect to FastAPI on `http://localhost:8000/api/*`.
