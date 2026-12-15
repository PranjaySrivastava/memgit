"""Shared Pydantic data contracts across Teams A, B, C, and D."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """API health status payload."""

    status: str
    service: str = "memgit"
    version: str = "0.1.0"


class VerifyResult(BaseModel):
    """Result returned by Team A LogStore.verify()."""

    valid: bool
    checked: int
    broken_seq: int | None = None
    error: str | None = None


class BlameStep(BaseModel):
    """Single hop in a provenance chain returned by blame()."""

    node_id: str
    node_type: str  # "source" | "fact" | "derived_fact"
    label: str
    text_span: str | None = None
    extractor_version: str | None = None
    signature_valid: bool = True


class BlameTrace(BaseModel):
    """Full provenance chain returned by Team B MemoryEngine.blame()."""

    fact_id: str
    status: str  # "active" | "revoked" | "untraceable"
    chain: list[BlameStep]
    latency_ms: float


class RollbackDiff(BaseModel):
    """Impact preview or execution result from Team B MemoryEngine.rollback()."""

    source_id: str
    preview: bool
    revoked_facts: list[str]
    rebuilt_facts: list[str]
    flagged_actions: list[str]
    latency_ms: float


class IngestReport(BaseModel):
    """Per-document ingestion summary handed off from Team C to Team D."""

    source_id: str | None = None
    uri: str
    status: str  # "ingested" | "blocked"
    facts_added: int = 0
    facts_quarantined: int = 0
    blocked_reason: str | None = None
    extractor_version: str = "fallback-v1"
    latency_ms: float = 0.0


class AgentResponse(BaseModel):
    """Demo AI Agent response with auditable fact citations."""

    action_id: str
    question: str
    answer: str
    cited_facts: list[str]
    flagged: bool = False
