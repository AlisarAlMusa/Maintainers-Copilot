from __future__ import annotations

import re

# (pattern, replacement) pairs — ordered so more specific patterns run first
_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"sk-[a-zA-Z0-9]{20,}"), "[REDACTED_OPENAI_KEY]"),
    (re.compile(r"ghp_[a-zA-Z0-9]{36,}"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"github_pat_[a-zA-Z0-9_]{40,}"), "[REDACTED_GITHUB_TOKEN]"),
    # JWT: starts with eyJ, three base64url segments
    (re.compile(r"eyJ[a-zA-Z0-9._-]{20,}"), "[REDACTED_JWT]"),
    # Bearer token in Authorization header
    (re.compile(r"Bearer\s+[^\s]{10,}"), "Bearer [REDACTED]"),
    # Database URLs with embedded credentials
    (re.compile(r"postgres(?:ql)?://[^:]+:[^@]+@"), "postgresql://[REDACTED]@"),
    # Key=value style secrets (case-insensitive on the key)
    (re.compile(r"(?i)\b(password|passwd|secret|api_key|apikey|token)\s*[=:]\s*\S+"), r"\1=[REDACTED]"),
]


def redact(text: str) -> str:
    """Apply all redaction patterns to text. Returns the sanitised string."""
    for pattern, replacement in _RULES:
        text = pattern.sub(replacement, text)
    return text
