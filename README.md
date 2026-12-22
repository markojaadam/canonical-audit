# canonical-audit

Detect distinct input values that collide after canonicalization.

Applications often treat values as unique before normalizing them (`Admin` and `admin`,
`Straße` and `STRASSE`). Before you add a unique constraint or change a key function,
`canonical-audit` reports which distinct values in your data would collide under it.
The key function can be any callable that returns a hashable value.

Status: pre-release. Requires Python 3.11 or later. No runtime dependencies.

## Install

    pip install canonical-audit

## Quickstart

```python
from canonical_audit import audit

report = audit(["Admin", "admin", "admin", "Straße", "STRASSE", "bob"])

assert report.distinct_originals == 5
assert report.duplicate_occurrences == 1  # the second "admin": not a collision
assert report.collision_rate == 0.8
assert [group.key for group in report.groups] == ["admin", "strasse"]
assert [original.value for original in report.groups[0].originals] == ["Admin", "admin"]

print(report.to_json())
```

Pass your own key function as the second argument:

```python
from canonical_audit import audit, casefold, compose, strip

report = audit(["a@example.org ", "A@example.org"], compose(strip, casefold))
assert report.collision_groups == 1
```

## API

    audit(values, normalize=identifier, *, on_error="raise", max_values=1_000_000) -> AuditReport

- `values`: any iterable, consumed once.
- `normalize`: the key function, called once for each occurrence of a hashable value.
  It is not called for an unhashable value.
- `on_error`: `"raise"` propagates the first failure (the normalizer's exception, or
  `TypeError` for an unhashable value or key). `"collect"` records it in `errors` and
  continues. Exceptions from the input iterable itself always propagate.
- `max_values`: reading more items than this raises `LimitExceeded`, a `ValueError`.

Normalizers: `nfc`, `nfkc`, `casefold`, `strip`, `collapse_whitespace`
(`" ".join(s.split())`). `compose(*fns)` applies functions left to right.
The default, `identifier`, is `compose(nfkc, casefold, nfkc, collapse_whitespace)`.

A value's identity is `(type(value), value)`, so `1`, `1.0` and `True` are three
originals. Keys are compared with ordinary Python equality, so the keys `1`, `1.0`
and `True` are the same key.

## Report fields

| Field | Meaning |
|---|---|
| `total_values` | Items read, including failed ones. |
| `failed` | Items that raised or were unhashable. |
| `distinct_originals` | Distinct successful values. |
| `duplicate_occurrences` | `total_values - failed - distinct_originals`. |
| `distinct_keys` | Distinct keys of successful values. |
| `collision_groups` | Number of keys shared by two or more distinct originals. |
| `colliding_originals` | Distinct originals that belong to a collision group. |
| `collision_rate` | `colliding_originals / distinct_originals` (denominator: distinct originals, not occurrences). `None` if there are no distinct originals. |
| `groups` | `CollisionGroup(key, originals)`, ordered by first occurrence. Each original is `Original(value, count, first_index)`. |
| `errors` | `ValueFailure(index, error_type)` for each failed item. |

Failed items are excluded from every count except `total_values` and `failed`.
Indexes are zero-based.

`to_dict()` adds `schema_version` and `tool`; `to_json()` serializes it with sorted keys.
A value or key is emitted as JSON if it is `None`, a `bool`, `int`, finite `float`,
`str`, or a tuple of these (emitted as an array). Anything else, including subclasses such
as enums, is emitted as its `repr()` with `"repr": true` next to it (on the original for
a value, on the group for a key). If the `repr` contains a memory address, cannot be
produced, or is not valid Unicode, the type name is used instead. Members of sets are
sorted by their text.

Reports contain your input values. Handle them with the same care as the input.

## Limitations

- No remediation or renaming: it reports collisions and changes nothing.
- No confusable or homoglyph detection.
- Not a security validator.
- Identity follows Python equality within a type: `0.0` and `-0.0` are one original,
  and so are `(1,)` and `(True,)`. Separate `nan` objects are separate originals.
- Each original is grouped under the key of its first successful occurrence, so the key
  function should be deterministic.
- Byte-identical output across runs also requires a deterministic `repr` for custom
  objects. A custom object whose `repr` lists the members of a set may vary between runs.

## Complexity and limits

One pass over the input, with one key function call per hashable item. Memory grows
with the number of distinct originals and, under `on_error="collect"`, with the number
of failures. `max_values` (default 1,000,000) bounds the number of items read; it does
not bound the size of each value.

## Alternatives

- `unicodedata` with `str.casefold`, grouping by hand.
- `precis-i18n`: implements the RFC 8265 (PRECIS) profiles, which enforce a standard form
  for strings; it does not report collisions in a corpus.
- Confusable-character libraries: address look-alike characters, which this package does not.
