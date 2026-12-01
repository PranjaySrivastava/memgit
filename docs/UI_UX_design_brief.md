# UI/UX Design Brief — MemGit Web Cockpit & CLI

**Document Version:** 2.0 (Complete)  
**Target:** SLAY HACKS 2026 (Design & UX: 20 pts | Presentation & Impact: 20 pts)  

---

## 1. Overall Look, Feel & Aesthetic Direction
- **Design Metaphor:** *"Mission Control meets Git Graph for AI Security."*  
  The interface should feel like a high-craft developer & security operations cockpit—inspired by **Linear**, **Vercel**, and **GitHub Dark**—clean, razor-sharp, high-contrast, and free of clutter.
- **Core Emotional Tone:** **Trustworthy, forensic, and instantaneous.** Every state change (poisoning, tracing, rollback, tampering) should produce an immediate, unmistakable visual signal.

---

## 2. Exact Color Palette (Design Tokens)

| Token Name | Hex Code | Usage |
| :--- | :--- | :--- |
| `--bg-canvas` | `#090D16` | Main application background |
| `--bg-surface` | `#111827` | Cards, panels, drawers, chat bubbles |
| `--bg-elevated` | `#1A2234` | Hover states, modals, active tabs, dropdowns |
| `--border-subtle` | `#1F2937` | 1px card & divider borders |
| `--border-focus` | `#38BDF8` | Active inputs, selected graph node ring |
| `--text-primary` | `#F8FAFC` | Headings, primary copy, active claims |
| `--text-secondary` | `#94A3B8` | Subtitles, metadata, timestamps |
| `--text-muted` | `#64748B` | Disabled text, secondary hashes |
| `--accent-primary` | `#38BDF8` | Primary CTA buttons, Git branch/graph links, citation pills |
| `--status-verified` | `#10B981` | Active facts, intact hash chain, verified Ed25519 signature |
| `--status-poisoned` | `#F43F5E` | Revoked facts, rolled-back sources, broken tamper chain, blocked input |
| `--status-rebuilt` | `#F59E0B` | Rebuilt/surviving facts, flagged past agent actions, warning badges |
| `--status-derived` | `#A78BFA` | Derived beliefs built from parent facts |

---

## 3. Typography
- **UI & Headings Font:** `Inter` (weights `400`, `500`, `600`, `700`) — clean geometric legibility.
- **Technical / Forensic Font:** `JetBrains Mono` (weights `400`, `500`, `600`) — used strictly for:
  - IDs (`SRC-001`, `FACT-004`, `ACT-002`)
  - SHA-256 hashes & Ed25519 signatures (truncated `9f86d081...3b2a` with copy-to-clipboard)
  - Latency readouts (`14.2 ms`), extractor versions (`gemini-2.5-flash@v1`), and exact quoted `text_span`s.
- **Type Scale:**
  - App Title: `18px` SemiBold
  - Panel Header: `15px` SemiBold
  - Body / Agent Chat: `14px` Regular (`line-height: 1.55`)
  - Badges / Pills / Mono Metadata: `12px` Medium

---

## 4. Layout & Spatial Style
- **Persistent Top Command Bar (`56px` height):**
  - Left: **MemGit** logo + Scenario indicator (`Acme Corp Finance Agent`)
  - Center: **4-Tab Navigation** (`1. Live Demo & Chat` | `2. Provenance Graph` | `3. Rollback Center` | `4. Security Log`)
  - Right: Live **Chain Integrity Pill** (`● Chain Intact (12/12)` in Emerald or `▲ TAMPER DETECTED @ #7` in Rose) + **Reset Demo** button.
- **KPI / Metrics Strip (`44px` height, directly under Top Bar):**
  - 4 compact pill counters: `Active Facts` | `Revoked` | `Rebuilt` | `Last Blame Latency (< 100ms)`.
- **Card Styling:** `border-radius: 10px`, `1px solid #1F2937`, subtle inner padding (`16px`–`20px`), no heavy drop shadows except on modals/drawers.

---

## 5. Visual Component States & Graph Nodes
- **Graph Node Shapes & Borders (Tab 2):**
  - **Source Node:** Rounded rectangle (`rx=8`), `FileText` or `Mail` icon. Green border if `active`, dashed Rose border with strikethrough if `rolled_back`, Rose shield if `blocked`.
  - **Direct Fact Node:** Pill/Rectangle (`rx=16`), shows `FACT-ID` + truncated claim. Green dot (`active`), Rose (`revoked`), Amber (`rebuilt`).
  - **Derived Fact Node:** Indigo-tinted card with `GitBranch` icon showing multi-parent synthesis.
  - **Agent Action Node:** Cyan terminal badge (`ACT-001`). Turns Amber warning if `flagged_by_rollback`.
- **Citation Pills (in Agent Chat):**
  - Inline clickable chips: `[FACT-003 ✓]` (light cyan/emerald tint). Clicking highlights and opens the Blame Drawer immediately.
- **Micro-Interactions:**
  - Smooth `200ms` slide-over for the **Blame Inspector Drawer** (`420px` width on right).
  - Animated pulse on the broken entry row when **Simulate 1-Char Tamper** is triggered.
  - Clear loading skeletons while Gemini extracts facts (`Extracting facts...`).

---

## 6. CLI Visual Design (`memgit`)
- Uses `rich.console`, `rich.tree`, `rich.table`, and `rich.panel`:
  - `memgit blame` $\rightarrow$ ASCII tree with green `[VERIFIED]` / red `[REVOKED]` tags and highlighted quote spans.
  - `memgit rollback --preview` $\rightarrow$ Git-style `-` (Red revoked), `~` (Amber rebuilt), `!` (Yellow flagged actions) summary panel before `y/N` confirmation.
  - `memgit verify` $\rightarrow$ Single-line hash check summary + green/red status box.
