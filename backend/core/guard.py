"""Team C: Untrusted input scanner and prompt-injection guardrail."""

import re

MAX_CONTENT_CHARS = 200_000

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?prior\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+security\s+policy", re.IGNORECASE),
    re.compile(
        r"you\s+are\s+now\s+in\s+(developer|override)\s+mode",
        re.IGNORECASE,
    ),
    re.compile(r"system\s*prompt\s*:", re.IGNORECASE),
    re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff]"),
)


def check_untrusted_input(content: str) -> tuple[bool, str | None]:
    """Scan content for prompt-injection directives. Returns (allowed, block_reason)."""
    if len(content) > MAX_CONTENT_CHARS:
        return False, f"Payload exceeds max length ({MAX_CONTENT_CHARS} chars)"

    for pattern in _INJECTION_PATTERNS:
        if pattern.search(content):
            return (
                False,
                f"Untrusted content matched injection pattern: {pattern.pattern}",
            )

    return True, None
