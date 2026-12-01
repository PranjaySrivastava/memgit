# Product Requirements Document (PRD) — MemGit: Agent Memory Version Control

**Project Name:** MemGit (Agent Memory Version Control)  
**Target Event:** SLAY HACKS 2026 (Deadline: Dec 8, 2026 @ 3:30 AM GMT+5:30)  
**Document Version:** 2.0 (Complete)  

---

## 1. Executive Summary & Actual Goal
AI agents learn continuously from documents, emails, and web pages, accumulating a persistent "memory" of facts and derived beliefs. Today, agent memory behaves like an unversioned, mutable database:
- If an untrusted or poisoned document plants a single false fact, the agent treats it as truth.
- Every downstream decision and derived belief built on top of that false fact becomes corrupted.
- Teams have no way to trace *where* a belief came from, *what* else depends on it, or *how* to cleanly remove the poisoned source without wiping the entire memory.

**The Actual Goal of MemGit:**  
Build a **version-controlled, tamper-evident memory system for AI agents** (both a full-stack interactive Web Application and a developer CLI) that records cryptographic provenance for every learned fact, traces any belief back to its source in `< 0.1s` (`blame`), surgically removes poisoned sources and rebuilds valid dependencies (`rollback`), and guarantees that even a 1-character edit to the history log is immediately detected (`verify`).

---

## 2. Who It Is For (Target Personas)

| Persona | Pain Point | How MemGit Helps |
| :--- | :--- | :--- |
| **AI Agent Developer** | Debugging hallucinations or indirect prompt injections in long-running RAG/agent systems is guesswork. | Gives them `git blame` and `git revert` equivalents for agent memory via CLI and visual dependency graph. |
| **Security & Compliance Reviewer** | Needs an audit trail proving where an AI agent learned a fact and whether the memory log was altered. | Provides an Ed25519 signature-chained log, signed fingerprint verification, and action-audit logs. |
| **Operations / End User** | Cannot trust an AI assistant that reads external emails/docs if a single phishing email can hijack future actions. | Lets them inspect citations on every agent answer, preview a rollback safely, and restore clean agent behavior in one click. |
| **Hackathon Judge (SLAY HACKS)** | Wants to immediately see real-world impact, responsible AI, technical depth, and a polished user journey. | Interactive 1-click "Poisoning Attack -> Blame -> Surgical Rollback -> Tamper Detection" live demo in the browser. |

---

## 3. What the Website & CLI Will Do (Functional Requirements)

### 3.1 Core Website Capabilities
1. **Interactive Demo Workspace (Live Agent + Document Ingestor):**
   - Users can paste text, upload `.txt`/`.md`/`.eml` files, or click **1-click Sample Scenarios** (*Clean Vendor Policy*, *Poisoned Phishing Email*, *Prompt Injection Attack*, *Corroborating Secondary Doc*).
   - Untrusted Input Guard scans incoming documents and blocks obvious prompt-injection payloads before they enter memory, returning a clear rejection report.
   - Users can chat with the **Demo AI Agent**, which answers strictly from active memory facts and renders clickable **Fact Citation Pills** (`[F-004]`) under every answer.
2. **Visual Provenance Explorer (`Blame` Graph):**
   - Interactive Directed Acyclic Graph (DAG) visualizing `Sources` $\rightarrow$ `Extracted Facts` $\rightarrow$ `Derived Beliefs` $\rightarrow$ `Agent Actions`.
   - Clicking any fact opens a **Blame Inspector Drawer** showing the complete chain back to the original source, exact highlighted text span, extractor version, timestamp, and cryptographic signature status.
3. **Surgical Recovery (`Rollback` Preview & Execution):**
   - Selecting any source lets the user click **Preview Rollback** to see a deterministic dry-run diff before committing:
     - **Revoked Facts (Red):** Facts that depended *solely* on the bad source.
     - **Rebuilt Facts (Amber):** Facts that touched the bad source but survive because another trusted source still supports them.
     - **Flagged Past Actions (Orange):** Actions the agent already took (e.g., drafting a payment instruction) using a revoked fact, so humans can follow up.
   - Clicking **Confirm Rollback** executes the rollback, logs a signed `ROLLBACK` event, and updates the live graph and agent immediately.
4. **Tamper-Evident Security Console (`Verify` & Snapshots):**
   - Displays the append-only SHA-256 + Ed25519 signature chain (`memory_log.jsonl`) and key rotation status.
   - Includes a **"Simulate 1-Char Tamper"** demo button that flips a single byte in the log so judges can watch `Verify` catch the exact broken sequence entry, followed by **"Restore from Snapshot"**.
5. **Metrics & Benchmark Bar:**
   - Live display of `blame` latency (target `< 100ms`), `rollback` latency, total active/revoked/rebuilt facts, and chain integrity status.

### 3.2 Developer CLI (`memgit`)
- `memgit ingest <file> --type <doc|email|web>` — Extract facts, commit to signed log, print per-document ingestion report.
- `memgit ask "<question>"` — Query the agent and print answer + cited `fact_id`s.
- `memgit blame <fact_id>` — Render a Rich terminal tree tracing the fact to its root source(s).
- `memgit rollback <source_id> [--preview]` — Show diff preview or execute surgical rollback.
- `memgit verify` — Validate every hash link, Ed25519 signature, and fingerprint file.
- `memgit snapshot create | restore <snap_id>` — Create or restore a verified history snapshot.

---

## 4. What the User Experience Should Be Like
- **Zero-Friction Onboarding:** Opening the website immediately loads a pre-seeded realistic scenario (*Acme Corp Finance Agent*) with clear guided walkthrough cues—no login wall or empty blank screen.
- **Immediate "Aha!" Moment:** Within 60 seconds, a user or judge can:
  1. Ask the agent *"Where do we wire Acme Vendor payments?"* $\rightarrow$ gets the legitimate bank account.
  2. Ingest the *Poisoned Phishing Email* $\rightarrow$ re-ask the question $\rightarrow$ watch the agent get hijacked into citing the attacker's account.
  3. Click the poisoned citation pill $\rightarrow$ trace it back to `phishing_email.eml` in `< 0.1s`.
  4. Click **Preview Rollback** $\rightarrow$ see which facts are deleted vs. rebuilt and which agent action was flagged $\rightarrow$ click **Confirm Rollback** $\rightarrow$ re-ask the agent and watch it immediately return the clean answer.
  5. Click **Simulate 1-Char Tamper** $\rightarrow$ watch the security console immediately catch the 1-byte edit $\rightarrow$ restore cleanly from snapshot.
- **Trust & Transparency:** Never silently delete data. Every operation produces an explicit preview, audit log entry, and human-readable status.

---

## 5. Non-Goals / Out of Scope (v1)
- Multi-tenant cloud auth / billing.
- Autonomous background attack prevention without human confirmation.
- Automatically reversing real-world external side effects (e.g., recalling a sent bank wire)—instead, MemGit logs affected `agent_actions` for human follow-up.

---

## 6. Success Criteria & SLAY HACKS Alignment
- **Innovation & Creativity (30 pts):** Novel "Git for Agent Memory" paradigm solving indirect prompt injection & memory poisoning.
- **Technical Execution (30 pts):** Real Ed25519 signatures, SHA-256 hash chaining, DAG transitive rollback with rebuild logic, `< 0.1s` trace, `< 5s` rollback at scale, full-stack web + CLI + `pytest` suite.
- **Design & UX (20 pts):** Dark-mode security/developer cockpit with interactive graph, diff modals, and 1-click scenarios.
- **Presentation & Impact (20 pts):** Clear real-world AI safety story, live tamper simulation, reproducible setup, and 2–4 min demo video.
