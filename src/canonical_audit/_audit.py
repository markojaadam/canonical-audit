"""Single-pass collision audit."""

from collections.abc import Callable, Hashable, Iterable
from dataclasses import dataclass
from typing import Any, Literal, TypeVar, overload

from ._report import AuditReport, CollisionGroup, Original, ValueFailure
from .normalizers import identifier

T = TypeVar("T")


class LimitExceeded(ValueError):
    """A documented hard limit was exceeded."""


@dataclass
class _Seen:
    value: Any
    first_index: int
    count: int = 1


@overload
def audit(
    values: Iterable[str],
    *,
    on_error: Literal["raise", "collect"] = "raise",
    max_values: int = 1_000_000,
) -> AuditReport: ...


@overload
def audit(
    values: Iterable[T],
    normalize: Callable[[T], Hashable],
    *,
    on_error: Literal["raise", "collect"] = "raise",
    max_values: int = 1_000_000,
) -> AuditReport: ...


def audit(
    values: Iterable[Any],
    normalize: Callable[[Any], Hashable] = identifier,
    *,
    on_error: Literal["raise", "collect"] = "raise",
    max_values: int = 1_000_000,
) -> AuditReport:
    """Report distinct values of ``values`` that share the key ``normalize(value)``.

    Args:
        values: Any iterable; it is consumed once.
        normalize: Key function, called once per hashable occurrence.
        on_error: ``"raise"`` propagates the first item failure; ``"collect"``
            records it in ``errors`` and continues.
        max_values: Largest number of items accepted.

    Raises:
        LimitExceeded: ``values`` has more than ``max_values`` items.
        TypeError: An argument has the wrong type, or, under ``"raise"``, a value
            or key is unhashable.
        ValueError: ``on_error`` or ``max_values`` is out of range.
    """
    if not callable(normalize):
        raise TypeError("normalize must be callable")
    if on_error not in ("raise", "collect"):
        raise ValueError("on_error must be 'raise' or 'collect'")
    if not isinstance(max_values, int) or isinstance(max_values, bool):
        raise TypeError("max_values must be an int")
    if max_values < 0:
        raise ValueError("max_values must not be negative")

    originals: dict[tuple[type, Any], _Seen] = {}
    keys: dict[Hashable, list[_Seen]] = {}
    errors: list[ValueFailure] = []
    total = 0

    for index, value in enumerate(values):
        if index >= max_values:
            raise LimitExceeded(f"input has more than max_values={max_values} items")
        total += 1
        try:
            identity = (type(value), value)
            seen = originals.get(identity)  # hashes the value before normalize runs
            key = normalize(value)
            members = keys.get(key)  # hashes the key
        except Exception as exc:
            if on_error == "raise":
                raise
            errors.append(ValueFailure(index, type(exc).__name__))
            continue

        if seen is not None:
            seen.count += 1
            continue
        seen = originals[identity] = _Seen(value, index)
        if members is None:
            keys[key] = [seen]
        else:
            members.append(seen)

    # Both dicts keep insertion order, so groups and originals are ordered by first_index.
    groups = tuple(
        CollisionGroup(key, tuple(Original(m.value, m.count, m.first_index) for m in members))
        for key, members in keys.items()
        if len(members) > 1
    )
    colliding = sum(len(group.originals) for group in groups)
    distinct = len(originals)
    return AuditReport(
        total_values=total,
        failed=len(errors),
        distinct_originals=distinct,
        duplicate_occurrences=total - len(errors) - distinct,
        distinct_keys=len(keys),
        collision_groups=len(groups),
        colliding_originals=colliding,
        collision_rate=colliding / distinct if distinct else None,
        groups=groups,
        errors=tuple(errors),
    )
