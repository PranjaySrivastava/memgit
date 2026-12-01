# Security Policy

## Supported Versions
MemGit is actively developed for **SLAY HACKS 2026** (`main` branch).

## Security Design Principles
- **Tamper-Evident Logging:** Every memory mutation is SHA-256 hash-chained and Ed25519 signed in an append-only log (`memory_log.jsonl`).
- **No Secret Commits:** Private keys (`*.pem`, `*.key`) and `.env` files are excluded via `.gitignore` and scanned in CI using Gitleaks.
- **Untrusted Input Guardrail:** Incoming documents pass through `backend/core/guard.py` to block prompt-injection payloads prior to extraction.

## Reporting a Vulnerability
If you discover a security issue in signing, log verification, rollback, or ingestion guardrails, please open a confidential report with the maintainers or mark the issue for Team A & Team D security review before public disclosure.
