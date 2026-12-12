"""Typed fail-closed errors."""

from __future__ import annotations


class BlackBoxError(Exception):
    """Base error — never silent."""


class SessionError(BlackBoxError):
    """Session path / lifecycle problems."""


class JournalError(BlackBoxError):
    """Hash-chain / journal integrity problems."""


class SealError(BlackBoxError):
    """Seal / verify failures."""


class ClaimError(BlackBoxError):
    """Readiness / claim refusals."""
