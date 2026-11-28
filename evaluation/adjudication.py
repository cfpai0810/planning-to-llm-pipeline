"""The adjudication log (the reviewer's Phase 4 brief, 4.5): evaluation/adjudication.jsonl.

A disagreement between a system and a golden answer is decided by hand and written here, never
in the golden file. Each entry is one JSON object on its own line, with exactly these fields:
the question's id, the arm, the cell's subject_sha256 (the hash of its specification, or of
its SQL for the baseline, or of its refusal when it has neither, as the results file writes
it), the decision (one class), the reason, who decided, and the date (YYYY-MM-DD). The scorer
applies an entry to every cell of that arm and question with that subject, and the report
lists every entry. The log is empty until the live run has been read.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from evaluation import classify

LOG = Path(__file__).resolve().parent / "adjudication.jsonl"
FIELDS = ("question", "arm", "subject_sha256", "decision", "reason", "decided_by", "date")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_HASH = re.compile(r"^[0-9a-f]{64}$")


class AdjudicationError(ValueError):
    """An entry that is not of the closed set, named by its line."""


def _problem(entry) -> str:
    if not isinstance(entry, dict) or set(entry) != set(FIELDS):
        return "it is not an object of exactly the log's fields"
    if not all(isinstance(entry[f], str) and entry[f].strip() for f in FIELDS):
        return "a field is not text"
    if entry["decision"] not in classify.CLASSES:
        return "its decision is not a class"
    if not _HASH.match(entry["subject_sha256"]):
        return "its subject_sha256 is not a SHA-256"
    if not _DATE.match(entry["date"]):
        return "its date is not YYYY-MM-DD"
    return ""


def read(path: Path | str = LOG) -> list:
    """Every entry of the log, in order; AdjudicationError names the first line that is not
    one. A blank line is not allowed either."""
    entries = []
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(),
                                  start=1):
        try:
            entry = json.loads(line)
        except ValueError:
            raise AdjudicationError(f"line {number} of {Path(path).name} is not JSON") from None
        problem = _problem(entry)
        if problem:
            raise AdjudicationError(f"line {number} of {Path(path).name}: {problem}")
        entries.append(entry)
    return entries


def decided(cell: dict, entries: list):
    """The decision that applies to a cell, or None."""
    for entry in entries:
        if (entry["arm"], entry["question"], entry["subject_sha256"]) == (
                cell["arm"], cell["question"], cell["subject_sha256"]):
            return entry["decision"]
    return None
