"""Redact secret-like keys before hashing digests.

Does not store secrets. Digests of redacted structures still bind shape/non-secret fields.
Never implies PASS.
"""

from __future__ import annotations

import re
from typing import Any

_SECRET_KEY = re.compile(
    r"(pass(word)?|secret|token|api[_-]?key|authorization|auth|bearer|private[_-]?key|"
    r"access[_-]?key|client[_-]?secret|cookie|session[_-]?key|jwt|credential)",
    re.IGNORECASE,
)
REDACTED = "[REDACTED]"


def is_secret_key(key: str) -> bool:
    return bool(_SECRET_KEY.search(str(key or "")))


def redact_for_digest(value: Any) -> Any:
    """Return a deep-copied structure with secret-like keys replaced by REDACTED."""
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            if is_secret_key(str(k)):
                out[str(k)] = REDACTED
            else:
                out[str(k)] = redact_for_digest(v)
        return out
    if isinstance(value, list):
        return [redact_for_digest(v) for v in value]
    if isinstance(value, tuple):
        return [redact_for_digest(v) for v in value]
    return value


def digest_safe_payload(value: Any) -> str:
    """Digest after redaction — preferred for MCP arguments/results."""
    from dup_blackbox.journal import digest_payload

    return digest_payload(redact_for_digest(value))
