"""Rows compared with the golden rows (the reviewer's Phase 4 brief, 4.3).

Precision: the precision the template writes a figure in (src/answer.shown), rounded half away
from zero: money in whole euros, a percentage (held as a fraction) and percentage points to
one decimal, euros per unit to two decimals, and a count (units, FTE) exact, as the template
writes it. A comparison's comparator has the metric's unit, and its variance the same unit,
or percentage points for a percentage.

Keys are matched after normalisation, against the members of the question's pair (the golden
file's members block): an entity by its code or its name; an account by its code or its name;
a region by its name; each case-insensitively; a month as 2026-06, June 2026 or Jun 2026; a
quarter as Q2. A key that matches no member is kept as it was given, so it matches no golden
key.

Phase 4e (the reviewer's verdict of 29 November, F4-1). Rows as read carry shaped: whether
every row is in the shape asked and every key names a member. The shape asked is the keys of
the dimensions asked, in that order, then the figures, and nothing else: for a baseline row,
exactly as many cells as dimensions plus figures, the figures numbers; for a governed answer,
the dimension columns asked and every figure's column. A member is, once read by key(), an
entity's or an account's code or an entity's region in the pair's members block, or one of
FY2026's own months (2026-01 to 2026-12) and quarters (Q1 to Q4), TIME_MEMBERS (the ruling of
29 November). The classifier calls rows that are not the golden rows silent_wrong only when
they are shaped, and unclassified otherwise.

The rows must be the same set; their order matters only when the question's ordered is true.
The fields compared are value, and comparator and variance when the golden row has them. A
governed answer gives them by name. A baseline row gives its members first, in the order
asked, then its figures: they are the last one or three numeric cells, in that order.

Every function here is pure: no file, no session, no clock.
"""

from __future__ import annotations

from collections import Counter
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext
from typing import Optional

PLACES = {"EUR": Decimal("1"), "%": Decimal("0.1"), "pp": Decimal("0.1"),
          "EUR per unit": Decimal("0.01")}
FIGURES = ("value", "comparator", "variance")
# FY2026's own time keys, as compare.key writes them: dim_time's on both pairs
# (tests/test_golden.py), and the only months and quarters that are members.
TIME_MEMBERS = {"month": tuple(f"2026-{m:02d}" for m in range(1, 13)),
                "quarter": ("Q1", "Q2", "Q3", "Q4")}
PRECISION = 60      # digits: a figure of the money type (38 digits) is rounded exactly
MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december")


def field_unit(unit: str, field: str) -> str:
    """The unit a field of a row is written in: a percentage's variance is in points."""
    return "pp" if field == "variance" and unit == "%" else unit


def figure(value, unit: str) -> Optional[str]:
    """A figure as the template writes it, as text without grouping; None when the value is no
    figure (text that is not a number, NULL, "not meaningful", a boolean)."""
    if value is None or isinstance(value, bool):
        return None
    try:
        if isinstance(value, Decimal):
            number = value
        elif isinstance(value, (int, float)):
            number = Decimal(repr(value)) if isinstance(value, float) else Decimal(value)
        else:
            number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None
    if not number.is_finite():
        return None
    with localcontext() as exact:
        exact.prec = PRECISION
        if unit == "%":
            number = number * 100
        if unit not in PLACES:
            return format(number.normalize(), "f")
        try:
            return format(number.quantize(PLACES[unit], rounding=ROUND_HALF_UP), "f")
        except InvalidOperation:          # more digits than PRECISION: no figure of the set
            return None


def is_number(value) -> bool:
    return isinstance(value, (int, float, Decimal)) and not isinstance(value, bool)


def _month(text: str) -> Optional[str]:
    low = text.lower()
    if len(low) == 7 and low[4] == "-" and low[:4].isdigit() and low[5:].isdigit():
        return low if 1 <= int(low[5:]) <= 12 else None
    parts = low.split()
    if len(parts) == 2 and parts[1].isdigit() and len(parts[1]) == 4:
        for number, name in enumerate(MONTHS, start=1):
            if parts[0] in (name, name[:3]):
                return f"{parts[1]}-{number:02d}"
    return None


def key(dimension: str, value, members: dict) -> str:
    """A member key as the golden rows write it, or the value as given when it matches none."""
    text = "" if value is None else str(value).strip()
    low = text.lower()
    if dimension == "entity":
        for code, name, _ in members["entities"]:
            if low in (code.lower(), name.lower()):
                return code
    elif dimension == "region":
        for _, _, region in members["entities"]:
            if low == region.lower():
                return region
    elif dimension == "account":
        for code, name in members["accounts"]:
            if low in (code.lower(), name.lower()):
                return code
    elif dimension == "month":
        return _month(text) or text
    elif dimension == "quarter":
        if len(low) == 2 and low[0] == "q" and low[1] in "1234":
            return low.upper()
    return text


def member(dimension: str, value: str, members: dict) -> bool:
    """Whether a key, as key() gives it, names a member of its dimension in the pair: an
    entity's or an account's code, an entity's region, or one of TIME_MEMBERS."""
    if dimension == "entity":
        return value in {code for code, _, _ in members["entities"]}
    if dimension == "region":
        return value in {region for _, _, region in members["entities"]}
    if dimension == "account":
        return value in {code for code, _ in members["accounts"]}
    return value in TIME_MEMBERS.get(dimension, ())


class Rows(list):
    """Rows as read, normalised like golden(), and shaped: whether every row is in the shape
    asked and every key names a member (see the module's notes)."""

    def __init__(self, rows, shaped: bool):
        super().__init__(rows)
        self.shaped = shaped


def _fields(question: dict) -> tuple:
    """The figures a row of this question carries."""
    first = question["golden_rows"][0] if question["golden_rows"] else {}
    return tuple(f for f in FIGURES if f in first) or ("value",)


def golden(question: dict) -> list:
    """The question's golden rows, normalised: (keys, figures) for each, in order."""
    dims = question["specification"]["dimensions"]
    fields = _fields(question)
    return [(tuple((d, row["keys"][d]) for d in dims),
             tuple(figure(Decimal(row[f]), field_unit(question["unit"], f)) for f in fields))
            for row in question["golden_rows"]]


def governed(question: dict, columns, rows, members: dict) -> Rows:
    """A governed answer's rows (columns as the Answer names them), normalised like golden():
    the dimension columns as keys, and the fields by name (None when the answer has none).
    Shaped when its dimension columns are the ones asked, every field has its column, and
    every key names a member."""
    names = [c[0] for c in columns]
    dims = [c[0] for c in columns if c[1] == "dimension"]
    fields = _fields(question)
    shaped = dims == list(question["specification"]["dimensions"]) and all(
        f in names for f in fields)
    found = []
    for row in rows:
        cells = dict(zip(names, row))
        keys = tuple((d, key(d, cells[d], members)) for d in dims)
        shaped = shaped and all(member(d, k, members) for d, k in keys)
        found.append((keys, tuple(figure(cells.get(f), field_unit(question["unit"], f))
                                  for f in fields)))
    return Rows(found, shaped)


def baseline(question: dict, rows, members: dict) -> Optional[Rows]:
    """A baseline query's rows normalised like golden(): its first cells as the keys of the
    dimensions asked, its last one or three numeric cells as the figures; None when a row has
    too few cells or too few numbers to be read so. Shaped when every row has exactly the
    keys then the figures, each figure a number, and every key names a member."""
    dims = question["specification"]["dimensions"]
    fields = _fields(question)
    found, shaped = [], True
    for row in rows:
        cells = list(row)
        numbers = [c for c in cells if is_number(c)]
        if len(cells) < len(dims) + len(fields) or len(numbers) < len(fields):
            return None
        keys = tuple((d, key(d, cells[i], members)) for i, d in enumerate(dims))
        shaped = (shaped and len(cells) == len(dims) + len(fields)
                  and all(is_number(c) for c in cells[len(dims):])
                  and all(member(d, k, members) for d, k in keys))
        found.append((keys, tuple(figure(v, field_unit(question["unit"], f))
                                  for v, f in zip(numbers[-len(fields):], fields))))
    return Rows(found, shaped)


def same(found: list, expected: list, ordered: bool) -> bool:
    """The same rows: the same list when ordered, the same set (with repeats) otherwise."""
    if ordered:
        return found == expected
    return Counter(found) == Counter(expected)
