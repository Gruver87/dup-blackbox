"""Redact secret-like keys before hashing digests.

Does not store secrets. Digests of redacted structures still bind shape/non-secret fields.
Never implies PASS.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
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


def preview_redact(value: Any) -> dict[str, Any]:
    """Inspection preview of redaction + digest. Does not persist secrets. Never PASS."""
    from dup_blackbox.journal import digest_payload

    redacted = redact_for_digest(value)
    return {
        "schema": "dup.blackbox.redact/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "digest": digest_payload(redacted),
        "redacted": redacted,
        "honesty": (
            "Redact preview replaces secret-like keys with [REDACTED] before digests. "
            "Does not store original secrets. Preview ≠ PASS / ≠ soak / ≠ authentic."
        ),
    }


def _esc(value: Any) -> str:
    text = "" if value is None else str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def render_html(data: dict[str, Any]) -> str:
    """Minimal HTML redact preview — honesty banner first; never paints PASS."""
    body = json.dumps(data.get("redacted"), ensure_ascii=False, indent=2)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox redact — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
pre{{background:#121a22;border:1px solid #2c3a4a;padding:0.75rem;overflow:auto;font-size:0.8rem;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
code{{color:#67e8f9;}}
</style></head><body>
<h1>DUP BlackBox redact</h1>
<div class="banner">{_esc(data.get("honesty") or data.get("error"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill">ok={_esc(data.get("ok"))}</span></p>
<p class="muted">digest <code>{_esc(data.get("digest"))}</code></p>
<pre>{_esc(body)}</pre>
</body></html>
"""


def write_redact_report(data: dict[str, Any], dest: Path, *, fmt: str = "json") -> dict[str, Any]:
    """Write redact preview as JSON or HTML. Never stores pre-redaction secrets."""
    out = dict(data)
    out.setdefault("schema", "dup.blackbox.redact/1")
    out.setdefault("ready", False)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(out), encoding="utf-8")
    else:
        dest.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    out["written"] = str(dest)
    out["format"] = fmt
    return out
