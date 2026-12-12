"""Claim gate — operator assertions never imply ready/PASS."""

from __future__ import annotations

import re
from typing import Any

from dup_blackbox.errors import ClaimError
from dup_blackbox.journal import SessionJournal, digest_payload
from dup_blackbox.seal import SEAL_NAME, verify_session

_FORBIDDEN = re.compile(
    r"\b(PASS|soak(?:ed)?|authentic|mainnet[- ]?ready|ready\s*[=:]\s*true)\b",
    re.IGNORECASE,
)


def assert_claim(journal: SessionJournal, text: str) -> dict[str, Any]:
    """Record claim.assert. Forbidden vocabulary → hard refuse (no event written)."""
    cleaned = (text or "").strip()
    if not cleaned:
        raise ClaimError("refuse: empty claim")
    if _FORBIDDEN.search(cleaned):
        raise ClaimError(
            "refuse: claim text uses banned readiness vocabulary "
            "(PASS / soak / authentic / mainnet-ready / ready=true) — "
            "BlackBox never certifies readiness"
        )
    ev = journal.append(
        "claim.assert",
        {"text": cleaned, "text_digest": digest_payload(cleaned), "ready": False},
    )
    return {
        "ok": True,
        "seq": ev.seq,
        "event_hash": ev.event_hash,
        "claim": cleaned,
        "ready": False,
        "honesty": "claim.assert is operator speech recorded in the journal — not verification.",
    }


def evaluate_readiness(journal: SessionJournal) -> dict[str, Any]:
    """Always ready=false. Reports what would still be required for a human review."""
    seal_path = journal.root / SEAL_NAME
    sealed = seal_path.is_file()
    verify_ok = False
    verify_detail = "seal.json missing"
    if sealed:
        try:
            v = verify_session(journal)
            verify_ok = bool(v.get("ok"))
            verify_detail = v.get("honesty") or "verified digests"
        except Exception as exc:  # noqa: BLE001
            verify_detail = str(exc)

    events = list(journal.iter_events())
    claims = [e for e in events if e.kind == "claim.assert"]
    gaps = [e for e in events if e.kind == "capture.gap"]
    missing: list[str] = []
    if not sealed:
        missing.append("blackbox seal")
    if sealed and not verify_ok:
        missing.append("blackbox verify ok")
    if not claims:
        missing.append("at least one claim.assert (optional for humans; still ≠ ready)")
    if gaps:
        missing.append(f"resolve or explain {len(gaps)} capture.gap event(s)")

    return {
        "ok": True,
        "ready": False,
        "sealed": sealed,
        "verify_ok": verify_ok,
        "verify_detail": verify_detail,
        "claims": len(claims),
        "capture_gaps": len(gaps),
        "missing_for_human_review": missing,
        "honesty": (
            "evaluate_readiness always returns ready=false. "
            "Seal+verify only bind observed bytes — never mission PASS. "
            "capture.gap marks unobserved intervals — never paints green."
        ),
    }
