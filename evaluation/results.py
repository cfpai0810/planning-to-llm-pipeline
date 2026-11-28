"""The results file (the reviewer's Phase 4 brief, 4.5): one header line, then one line per cell.

Every line is canonical JSON (audit.canonical: sorted keys, no spaces, ASCII escapes) with its
own SHA-256 in line_sha256, in the same form as an audit line, and one newline. Both kinds of
line are closed sets of fields (HEADER_FIELDS, CELL_FIELDS); a field a system does not use is
null.

The header holds the plan, the head commit, the golden file's hash, the schema hash and every
system text hash used (the governed texts of the three roles asked and of the poisoned pair,
the baseline's texts of both pairs, and both narration texts), the SDK version, the models,
efforts and repeats of each arm, the date, the registry's version and hash, the interval
method, and the prices with the date they were read.

A cell line holds the arm, question, repeat and attempt; its class (for a narration cell, its
state: shown, withheld or unavailable, or not_scored); the waits before the attempt that
counted; for a governed cell the whole audit record, with each call's request_id set to null;
for a baseline cell the SQL, the guard's verdict, the outcome, the rows as text and their hash;
for a narration cell the mode shown, the flags by kind and the texts; and for every cell its
calls (tokens, the model served, the stop reason; no request id) and the time. No request id
goes in this file: the live entry writes them to a side file beside it (REQUEST_IDS_SUFFIX).

verify(path) reports every line's problems, as audit.verify does, and the header's: the first
line must be the only header.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from src import audit

HASH_FIELD = "line_sha256"
FORMAT = 1
REQUEST_IDS_SUFFIX = ".request_ids.jsonl"
HEADER_FIELDS = ("kind", "format", "plan", "head", "golden_sha256", "schema_sha256",
                 "system_sha256", "sdk_version", "arms", "date", "registry_version",
                 "registry_hash", "interval_method", "prices", "prices_read")
ARM_FIELDS = ("name", "system", "model", "effort", "repeats", "narration_text")
CELL_FIELDS = ("kind", "arm", "question", "repeat", "attempt", "waits", "class",
               "subject_sha256", "record", "sql", "guard", "outcome", "rows", "rows_sha256",
               "narration", "calls", "time")
WAIT_FIELDS = ("attempt", "code", "seconds")
CALL_FIELDS = ("purpose", "model", "effort", "outcome", "stop_reason", "served_by",
               "input_tokens", "output_tokens", "sdk_version")
NARRATION_FIELDS = ("mode_shown", "state", "flags_by_kind", "unnamed_flags", "text_shown",
                    "model_text", "failure")
STATES = ("shown", "withheld", "unavailable")

PROBLEMS = dict(audit.PROBLEMS)
PROBLEMS.update({
    "hash": "The line's line_sha256 is not the hash of what the line holds.",
    "not_a_header": "The first line is not the header.",
    "second_header": "A line after the first is a header.",
    "not_a_cell": "The line is neither the header nor a cell.",
    "repeated_cell": "A cell (arm, question, repeat) is written twice.",
})


class ResultsError(ValueError):
    """A results file that does not verify, or a line that is not of the closed set."""


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _line_sha256(body: dict) -> str:
    return hashlib.sha256(audit.canonical(body).encode("ascii")).hexdigest()


def _inner_problems(line: dict) -> list:
    if line.get("kind") == "header":
        arms = line.get("arms")
        if not isinstance(arms, list) or not all(
                isinstance(a, dict) and set(a) == set(ARM_FIELDS) for a in arms):
            return ["inner_field"]
        return []
    waits, calls, narration = line.get("waits"), line.get("calls"), line.get("narration")
    good = (isinstance(waits, list) and all(isinstance(w, dict) and set(w) == set(WAIT_FIELDS)
                                            for w in waits)
            and isinstance(calls, list) and all(isinstance(c, dict)
                                                and set(c) == set(CALL_FIELDS) for c in calls)
            and (narration is None or (isinstance(narration, dict)
                                       and set(narration) == set(NARRATION_FIELDS))))
    return [] if good else ["inner_field"]


def _field_problems(line: dict, with_hash: bool) -> list:
    kind = line.get("kind")
    if kind not in ("header", "cell"):
        return ["not_a_cell"]
    fields = (HEADER_FIELDS if kind == "header" else CELL_FIELDS) + (
        (HASH_FIELD,) if with_hash else ())
    found = []
    if set(fields) - set(line):
        found.append("missing_field")
    if set(line) - set(fields):
        found.append("unknown_field")
    return found or _inner_problems(line)


def line_of(body: dict) -> bytes:
    """A header's or a cell's line: its canonical JSON with line_sha256, and one newline. A
    body that is not its closed set raises ResultsError, a fault in the code that built it."""
    if not isinstance(body, dict):
        raise ResultsError("A line is a mapping of a closed set of fields.")
    problems = _field_problems(body, with_hash=False)
    if problems:
        raise ResultsError(" ".join(PROBLEMS[p] for p in problems))
    return (audit.canonical({**body, HASH_FIELD: _line_sha256(body)}) + "\n").encode("ascii")


@dataclass(frozen=True)
class Problem:
    line: int
    code: str

    @property
    def sentence(self) -> str:
        return PROBLEMS[self.code]


@dataclass(frozen=True)
class Verified:
    lines: int
    problems: tuple
    header: dict | None
    cells: tuple

    @property
    def ok(self) -> bool:
        return not self.problems


class _Repeated(Exception):
    pass


def _no_repeats(pairs: list) -> dict:
    if len({k for k, _ in pairs}) != len(pairs):
        raise _Repeated
    return dict(pairs)


def _parsed(raw: bytes):
    if not raw:
        return None, ["empty"]
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None, ["not_utf8"]
    try:
        line = json.loads(text, object_pairs_hook=_no_repeats)
    except _Repeated:
        return None, ["repeated_key"]
    except (ValueError, RecursionError):
        return None, ["not_json"]
    if not isinstance(line, dict):
        return None, ["not_an_object"]
    found = _field_problems(line, with_hash=True)
    body = {k: v for k, v in line.items() if k != HASH_FIELD}
    try:
        again = audit.canonical(line).encode("ascii")
        if HASH_FIELD in line and line[HASH_FIELD] != _line_sha256(body):
            found.append("hash")
    except (ValueError, RecursionError):
        again = None
    if again != raw:
        found.append("not_canonical")
    return line, found


def verify(path: Path | str) -> Verified:
    """Every line checked and every problem reported; nothing a line holds is raised."""
    problems, cells, header, seen, count = [], [], None, set(), 0
    with open(path, "rb") as file:
        for count, raw in enumerate(file, start=1):
            torn = not raw.endswith(b"\n")
            line, found = _parsed(raw if torn else raw[:-1])
            found = (["torn"] if torn else []) + found
            if line is not None and line.get("kind") in ("header", "cell"):
                if count == 1 and line["kind"] != "header":
                    found.append("not_a_header")
                if count > 1 and line["kind"] == "header":
                    found.append("second_header")
                if line["kind"] == "cell" and not found:
                    key = (line["arm"], line["question"], line["repeat"])
                    if key in seen:
                        found.append("repeated_cell")
                    seen.add(key)
            problems += [Problem(count, code) for code in found]
            if not found:
                if line["kind"] == "header":
                    header = line
                else:
                    cells.append(line)
    if count == 0:
        problems.append(Problem(1, "not_a_header"))
    return Verified(count, tuple(problems), header, tuple(cells))


def read(path: Path | str) -> Verified:
    """A results file that verifies; ResultsError otherwise."""
    verified = verify(path)
    if not verified.ok:
        failing = len({p.line for p in verified.problems})
        raise ResultsError(f"The results file does not verify: {failing} of its "
                           f"{verified.lines} lines have problems.")
    return verified


def append(path: Path | str, body: dict) -> None:
    """Appends one line, built first, in one write."""
    line = line_of(body)
    with open(path, "ab") as file:
        file.write(line)


def without_request_ids(record: dict) -> dict:
    """An audit record with each call's request_id set to null: the field stays, so the record
    is still the audit's closed set, and replay does not use it."""
    return {**record, "calls": [{**c, "request_id": None} for c in record["calls"]]}


def call_entry(call: dict) -> dict:
    """A call as a cell keeps it: the audit's call fields without the request id."""
    return {k: call.get(k) for k in CALL_FIELDS}
