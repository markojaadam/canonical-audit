import json
import os
import re
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import FrozenInstanceError
from enum import IntEnum, StrEnum
from pathlib import Path
from typing import Any

import pytest

from canonical_audit import (
    LimitExceeded,
    ValueFailure,
    audit,
    casefold,
    collapse_whitespace,
    compose,
    identifier,
    nfc,
    nfkc,
    strip,
)


def _same(_: Any) -> str:
    return "k"


def test_normalizers() -> None:
    assert nfc("e\u0301") == "\u00e9"
    assert nfkc("\ufb01") == "fi"
    assert casefold("Straße") == "strasse"
    assert strip("  a  b ") == "a  b"
    assert collapse_whitespace(" a \t\n b ") == "a b"
    assert identifier("  \uff21\u00a0B ") == "a b"
    assert compose(str.strip, len)("  ab ") == 2
    assert compose()("x") == "x"
    with pytest.raises(TypeError):
        compose("not callable")  # type: ignore[arg-type]


@pytest.mark.parametrize("fn", [nfc, nfkc, casefold, strip, collapse_whitespace])
def test_normalizers_reject_non_strings(fn: Any) -> None:
    with pytest.raises(TypeError):
        fn(1)


@pytest.mark.parametrize("fn", [nfc, nfkc, casefold, strip, collapse_whitespace, identifier])
def test_normalizers_return_plain_str_for_subclasses(fn: Any) -> None:
    class Name(StrEnum):
        A = "a"

    assert type(fn(Name.A)) is str
    assert fn(Name.A) == "a"
    group = audit([Name.A, "a"], fn).to_dict()["groups"][0]
    assert group["key"] == "a"
    assert "repr" not in group


def test_non_string_input_with_default_normalizer() -> None:
    report = audit(["a", None], on_error="collect")  # type: ignore[call-overload]
    assert report.errors == (ValueFailure(1, "TypeError"),)


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"on_error": "ignore"}, ValueError),
        ({"max_values": -1}, ValueError),
        ({"max_values": 1.5}, TypeError),
        ({"max_values": True}, TypeError),
        ({"normalize": None}, TypeError),
    ],
)
def test_invalid_arguments_fail_before_consumption(
    kwargs: dict[str, Any], error: type[Exception]
) -> None:
    def never() -> Iterator[str]:
        raise AssertionError("consumed")
        yield ""

    with pytest.raises(error):
        audit(never(), **kwargs)


def test_non_iterable_input() -> None:
    with pytest.raises(TypeError):
        audit(5)  # type: ignore[call-overload]


def test_zero_limit() -> None:
    assert audit([], max_values=0).total_values == 0
    with pytest.raises(LimitExceeded):
        audit(["a"], max_values=0)


def test_iterator_and_base_exceptions_propagate_under_collect() -> None:
    def broken() -> Iterator[str]:
        yield "a"
        raise OSError("source failed")

    with pytest.raises(OSError):
        audit(broken(), on_error="collect")

    def interrupt(_: str) -> str:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        audit(["a"], interrupt, on_error="collect")


def test_failed_later_occurrence_is_not_counted() -> None:
    results = iter(["k", []])
    report = audit(["a", "a"], lambda _: next(results), on_error="collect")
    assert (report.failed, report.distinct_originals, report.duplicate_occurrences) == (1, 1, 0)


def test_order_follows_first_successful_occurrence() -> None:
    attempts: list[str] = []

    def flaky(value: str) -> str:
        attempts.append(value)
        if len(attempts) == 1:
            raise RuntimeError
        return value.casefold()

    report = audit(["b", "a", "A", "B", "b"], flaky, on_error="collect")
    assert [g.key for g in report.groups] == ["a", "b"]
    assert [o.first_index for o in report.groups[1].originals] == [3, 4]


def test_report_is_frozen_and_has_header() -> None:
    report = audit([])
    assert list(report.to_dict())[:2] == ["schema_version", "tool"]
    assert report.to_dict()["tool"] == "canonical-audit"
    with pytest.raises(FrozenInstanceError):
        report.total_values = 1  # type: ignore[misc]


class _Opaque:
    pass


class _Number(IntEnum):
    ONE = 1


class _BadRepr:
    def __repr__(self) -> str:
        raise RuntimeError


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (b"a", "b'a'"),
        (float("nan"), "nan"),
        (float("-inf"), "-inf"),
        ("\ud800", "'\\ud800'"),
        (_Number.ONE, "<_Number.ONE: 1>"),
        (_Opaque(), "_Opaque"),
        ((_Opaque(),), "tuple"),
        (print, "<built-in function print>"),
        (_BadRepr(), "_BadRepr"),
        (frozenset({"b", "a"}), "frozenset({'a', 'b'})"),
        (frozenset(), "frozenset()"),
        ((frozenset({2, 1}),), "(frozenset({1, 2}),)"),
        ((b"x", 1), "(b'x', 1)"),
        (10**5000, "int"),
    ],
    ids=lambda item: type(item).__name__,
)
def test_repr_fallback(value: Any, text: str) -> None:
    group = json.loads(audit([value, "other"], _same).to_json())["groups"][0]
    assert group["originals"][0] == {"value": text, "repr": True, "count": 1, "first_index": 0}
    assert "repr" not in group["originals"][1]


def test_json_values_and_keys() -> None:
    group = audit([("a", 1), None], lambda _: (1, "x")).to_dict()["groups"][0]
    assert "repr" not in group
    assert json.loads(json.dumps(group["key"])) == [1, "x"]
    assert [o["value"] for o in group["originals"]] == [("a", 1), None]
    flagged = audit(["a", "b"], lambda _: b"k").to_dict()["groups"][0]
    assert (flagged["key"], flagged["repr"]) == ("b'k'", True)


def test_deeply_nested_tuple() -> None:
    value: Any = ()
    for _ in range(5000):
        value = (value,)
    try:
        report = audit([value, "other"], _same, on_error="collect")
    except RecursionError:  # pragma: no cover
        pytest.fail("rendering must not overflow")
    assert report.to_json()


_HASH_SCRIPT = """
from canonical_audit import audit
values = ["b a c", "c b a", "d e", "e d", "d e"]
print(audit(values, lambda s: frozenset(s.split())).to_json())
"""


def test_determinism_across_hash_seeds() -> None:
    def run(seed: str) -> str:
        env = {**os.environ, "PYTHONHASHSEED": seed, "PYTHONIOENCODING": "utf-8"}
        done = subprocess.run(
            [sys.executable, "-c", _HASH_SCRIPT], env=env, capture_output=True, check=True
        )
        return done.stdout.decode("utf-8")

    assert len({run(seed) for seed in ("0", "1", "2", "3", "4")}) == 1


def test_readme_quickstart() -> None:
    readme = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```python\n(.*?)```", readme, re.DOTALL)
    assert blocks
    for block in blocks:
        exec(compile(block, "README.md", "exec"), {})
