import json
import unicodedata
from collections.abc import Iterator
from typing import Any

import pytest

from canonical_audit import LimitExceeded, ValueFailure, audit, identifier, nfc

EXAMPLE = ["Admin", "admin", "admin", "Straße", "STRASSE", "bob"]


def test_ac01_example() -> None:
    report = audit(EXAMPLE)
    assert report.total_values == 6
    assert report.failed == 0
    assert report.distinct_originals == 5
    assert report.duplicate_occurrences == 1
    assert report.distinct_keys == 3
    assert report.collision_groups == 2
    assert report.colliding_originals == 4
    assert report.collision_rate == 0.8
    assert [group.key for group in report.groups] == ["admin", "strasse"]
    assert [[(o.value, o.count, o.first_index) for o in g.originals] for g in report.groups] == [
        [("Admin", 1, 0), ("admin", 2, 1)],
        [("Straße", 1, 3), ("STRASSE", 1, 4)],
    ]


def test_ac02_composed_and_decomposed_collide_under_nfc() -> None:
    composed = unicodedata.normalize("NFC", "café")
    decomposed = unicodedata.normalize("NFD", "café")
    assert composed != decomposed
    report = audit([composed, decomposed], nfc)
    assert report.collision_groups == 1
    assert report.groups[0].key == composed


def test_ac03_only_duplicates() -> None:
    report = audit(["a", "a", "a"])
    assert report.groups == ()
    assert report.duplicate_occurrences == 2
    assert report.collision_rate == 0.0


def test_ac04_no_collisions_and_empty() -> None:
    assert audit(["a", "b"]).groups == ()
    empty = audit([])
    assert (empty.total_values, empty.distinct_originals, empty.distinct_keys) == (0, 0, 0)
    assert empty.collision_rate is None
    assert json.loads(empty.to_json())["collision_rate"] is None


def test_ac05_types_stay_distinct_originals() -> None:
    report = audit([1, 1.0, True], lambda v: v)
    assert report.distinct_originals == 3
    assert report.distinct_keys == 1
    assert report.collision_groups == 1
    group = json.loads(report.to_json())["groups"][0]
    assert [type(o["value"]) for o in group["originals"]] == [int, float, bool]


def _boom(value: str) -> str:
    if value == "bad":
        raise RuntimeError("cannot normalize")
    return value


def test_ac06_raising_normalizer_and_unhashable() -> None:
    with pytest.raises(RuntimeError):
        audit(["ok", "bad"], _boom)
    report = audit(["ok", "bad", "ok"], _boom, on_error="collect")
    assert report.errors == (ValueFailure(1, "RuntimeError"),)
    assert (report.total_values, report.failed, report.distinct_originals) == (3, 1, 1)
    assert report.duplicate_occurrences == 1

    calls: list[Any] = []

    def key_of(value: Any) -> Any:
        calls.append(value)
        return [value] if value == "listkey" else value

    values: list[Any] = [["unhashable"], "listkey", "fine"]
    for bad in values[:2]:
        with pytest.raises(TypeError):
            audit([bad], key_of)
    calls.clear()
    report = audit(values, key_of, on_error="collect")
    assert report.errors == (ValueFailure(0, "TypeError"), ValueFailure(1, "TypeError"))
    assert (report.distinct_originals, report.distinct_keys) == (1, 1)
    assert calls == ["listkey", "fine"]
    assert values == [["unhashable"], "listkey", "fine"]


def test_ac07_limit() -> None:
    assert audit(["a", "b"], max_values=2).total_values == 2
    calls: list[str] = []

    def key_of(value: str) -> str:
        calls.append(value)
        return value

    with pytest.raises(LimitExceeded):
        audit(["a", "b", "c"], key_of, max_values=2, on_error="collect")
    assert calls == ["a", "b"]
    assert issubclass(LimitExceeded, ValueError)


def test_ac08_generator_and_determinism() -> None:
    pulled = 0

    def generate() -> Iterator[str]:
        nonlocal pulled
        for value in EXAMPLE:
            pulled += 1
            yield value

    first = audit(generate(), identifier).to_json()
    assert pulled == len(EXAMPLE)
    assert first == audit(generate(), identifier).to_json()
    assert first == audit(EXAMPLE).to_json()
