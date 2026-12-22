"""Detect distinct input values that collide after canonicalization."""

from ._audit import LimitExceeded, audit
from ._report import AuditReport, CollisionGroup, Original, ValueFailure
from .normalizers import casefold, collapse_whitespace, compose, identifier, nfc, nfkc, strip

__all__ = [
    "AuditReport",
    "CollisionGroup",
    "LimitExceeded",
    "Original",
    "ValueFailure",
    "audit",
    "casefold",
    "collapse_whitespace",
    "compose",
    "identifier",
    "nfc",
    "nfkc",
    "strip",
]
