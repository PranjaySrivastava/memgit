# Contributing to MemGit

Thank you for contributing to **MemGit (Agent Memory Version Control)**!

## Getting Started
1. Read [docs/brain.md](docs/brain.md) for the complete system architecture and handoff contracts.
2. Create a feature branch from `main` (e.g. `feat/team-a-log`, `feat/team-b-rollback`, `feat/team-c-ingest`, `feat/team-d-ui`).
3. Install backend dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Run checks locally before opening a Pull Request:
   ```bash
   ruff check .
   ruff format --check .
   pytest -v
   ```

## Review Rules
- All PRs must pass CI (`PR Checks`, `Backend Tests`, `Frontend Tests`, `Code Quality`).
- **Two-Team Review Rule:** Any change to signing/cryptography (`backend/core/crypto.py`) or rollback logic (`backend/core/engine.py`) requires review from **at least 2 members from different teams**.
- Never commit `.env`, API keys, or `.pem` private signing keys.
