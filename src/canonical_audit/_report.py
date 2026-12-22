"""Result objects and their JSON rendering."""

import json
import math
import re
from dataclasses import dataclass
from typing import Any

_ADDRESS = re.compile(r"(?:\bat |\bobject |@)0x[0-9a-fA-F]{4,}")
_MAX_JSON_DEPTH = 100


@dataclass(frozen=True)
class Original:
    """One distinct input value inside a collision group."""

    value: Any
    count: int
    first_index: int


@dataclass(frozen=True)
class CollisionGroup:
    """Two or more distinct originals that share a key."""

    key: Any
    originals: tuple[Original, ...]


@dataclass(frozen=True)
class ValueFailure:
    """One input item that could not be processed."""

    index: int
    error_type: str


@dataclass(frozen=True)
class AuditReport:
    """Outcome of :func:`canonical_audit.audit`."""

    total_values: int
    failed: int
    distinct_originals: int
    duplicate_occurrences: int
    distinct_keys: int
    collision_groups: int
    colliding_originals: int
    collision_rate: float | None
    groups: tuple[CollisionGroup, ...]
    errors: tuple[ValueFailure, ...]

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary."""
        return {
            "schema_version": 1,
            "tool": "canonical-audit",
            "total_values": self.total_values,
            "failed": self.failed,
            "distinct_originals": self.distinct_originals,
            "duplicate_occurrences": self.duplicate_occurrences,
            "distinct_keys": self.distinct_keys,
            "collision_groups": self.collision_groups,
            "colliding_originals": self.colliding_originals,
            "collision_rate": self.collision_rate,
            "groups": [_group_dict(group) for group in self.groups],
            "errors": [
                {"index": error.index, "error_type": error.error_type} for error in self.errors
            ],
        }

    def to_json(self) -> str:
        """Serialize :meth:`to_dict` deterministically."""
        return json.dumps(
            self.to_dict(), sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False
        )


def _group_dict(group: CollisionGroup) -> dict[str, Any]:
    originals = [
        {**_field("value", o.value), "count": o.count, "first_index": o.first_index}
        for o in group.originals
    ]
    return {**_field("key", group.key), "originals": originals}


def _field(name: str, value: Any) -> dict[str, Any]:
    """Emit ``value`` as JSON if possible, otherwise as text flagged with ``repr``."""
    if _is_json(value, 0):
        return {name: value}
    return {name: _safe_repr(value), "repr": True}


def _is_json(value: Any, depth: int) -> bool:
    # Exact types only: subclasses (enums, named tuples) would lose their identity.
    kind = type(value)
    if value is None or kind is bool:
        return True
    if kind is str:
        return _is_utf8(value)
    if kind is int:
        try:
            str(value)
        except ValueError:  # over the interpreter's integer digit limit
            return False
        return True
    if kind is float:
        return math.isfinite(value)
    if kind is tuple and depth < _MAX_JSON_DEPTH:
        return all(_is_json(item, depth + 1) for item in value)
    return False


def _is_utf8(text: str) -> bool:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:  # lone surrogates
        return False
    return True


def _safe_repr(value: Any) -> str:
    try:
        text = _stable_repr(value)
    except Exception:
        return type(value).__name__
    if _ADDRESS.search(text) or not _is_utf8(text):
        return type(value).__name__
    return text


def _stable_repr(value: Any) -> str:
    """``repr`` that does not depend on set iteration order for sets and tuples."""
    if isinstance(value, (set, frozenset)):
        items = ", ".join(sorted(_stable_repr(item) for item in value))
        return f"{type(value).__name__}({{{items}}})" if value else f"{type(value).__name__}()"
    if type(value) is tuple:
        items = ", ".join(_stable_repr(item) for item in value)
        return f"({items},)" if len(value) == 1 else f"({items})"
    return repr(value)
