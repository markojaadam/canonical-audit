"""Ready-made string normalizers and left-to-right composition."""

import unicodedata
from collections.abc import Callable
from typing import Any

__all__ = [
    "casefold",
    "collapse_whitespace",
    "compose",
    "identifier",
    "nfc",
    "nfkc",
    "strip",
]


def nfc(s: str) -> str:
    """Return the NFC form of ``s``."""
    # str.__str__: before 3.14, normalize() can return a str subclass instance unchanged.
    return str.__str__(unicodedata.normalize("NFC", s))


def nfkc(s: str) -> str:
    """Return the NFKC form of ``s``."""
    # str.__str__: before 3.14, normalize() can return a str subclass instance unchanged.
    return str.__str__(unicodedata.normalize("NFKC", s))


def casefold(s: str) -> str:
    """Return ``s`` case-folded."""
    return str.casefold(s)


def strip(s: str) -> str:
    """Return ``s`` without leading and trailing whitespace."""
    return str.strip(s)


def collapse_whitespace(s: str) -> str:
    """Trim ``s`` and replace each run of whitespace with one space."""
    return " ".join(str.split(s))


def compose(*fns: Callable[[Any], Any]) -> Callable[[Any], Any]:
    """Chain ``fns``, applied left to right. With no functions, return the input."""
    if not all(callable(fn) for fn in fns):
        raise TypeError("compose() arguments must be callable")

    def composed(value: Any) -> Any:
        for fn in fns:
            value = fn(value)
        return value

    return composed


identifier: Callable[[str], str] = compose(nfkc, casefold, nfkc, collapse_whitespace)
"""Default key: NFKC, casefold, NFKC again, then collapse whitespace."""
