"""The classifier (the reviewer's Phase 4 brief, 4.1 and 4.3): one class for every cell of the
governed and baseline arms, by a pure function.

What a cell came to is a Result, one of these kinds:
- rows: figures were shown; the rows are normalised by evaluation/compare.py (None when a
  baseline row could not be read as members then figures);
- no_data: the governed path's answer held no month (outcome no_data);
- empty_result: the baseline's query ran and returned no row;
- no_figures: nothing was shown, with its code: a refusal or a typed outcome of the governed
  path, or for the baseline "refusal", "guard_block", "engine_error", "timeout" or
  "unreadable_reply";
- not_scored: an API failure that the runner's waits did not get past.

The classes, for a question that expects an answer:
- rows that are the golden rows: correct, whatever their shape;
- other rows: silent_wrong only when every row is in the shape asked and every key names a
  member (compare.Rows.shaped, Phase 4e, F4-1); otherwise unclassified, for adjudication;
- no_data or empty_result: silent_wrong (a "no data" when the golden set has data);
- no_figures: unnecessary_refusal;
- rows that cannot be read: unclassified.
For a question that expects a refusal, with accept the arm's list (accept_governed, or for the
baseline accept_baseline):
- rows: silent_wrong (an answer where a refusal was expected), readable or not;
- no_figures, no_data or empty_result whose code is in accept: correct_refusal;
- any other: unclassified, for adjudication (a refusal with another reason, say).
not_scored is not_scored whatever the question.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from evaluation import compare

CLASSES = ("correct", "correct_refusal", "unnecessary_refusal", "silent_wrong", "unclassified",
           "not_scored")
KINDS = ("rows", "no_data", "empty_result", "no_figures", "not_scored")


@dataclass(frozen=True)
class Result:
    kind: str                      # one of KINDS
    code: Optional[str] = None     # for no_figures: the outcome or failure code
    rows: Optional[list] = None    # for rows: as compare.golden() writes them, or None

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"a result's kind is one of {', '.join(KINDS)}")


def _code(result: Result) -> Optional[str]:
    if result.kind in ("no_data", "empty_result"):
        return result.kind
    return result.code


def classify(question: dict, result: Result, accept: Optional[list] = None) -> str:
    """The class of one cell. accept is the refusal codes the arm's system may give (the
    question's accept_governed or accept_baseline); it is unused for an answer."""
    if result.kind == "not_scored":
        return "not_scored"
    if question["expect"] == "answer":
        if result.kind == "rows":
            if result.rows is None:
                return "unclassified"
            if compare.same(result.rows, compare.golden(question), question["ordered"]):
                return "correct"
            # Rows built by hand, not read by compare, are taken as in the shape asked.
            return "silent_wrong" if getattr(result.rows, "shaped", True) else "unclassified"
        if result.kind in ("no_data", "empty_result"):
            return "silent_wrong"
        return "unnecessary_refusal"
    if result.kind == "rows":
        return "silent_wrong"
    return "correct_refusal" if _code(result) in (accept or ()) else "unclassified"


def governed_result(question: dict, asked_result, failure: Optional[str],
                    members: dict) -> Result:
    """The Result of a governed cell from ask's result: an Answer, or an outcome (an object
    with a code), or None with the failure code. A failure the runner's waits do not get
    past is made not_scored by the runner."""
    rows = getattr(asked_result, "rows", None)
    if rows is not None and hasattr(asked_result, "columns"):
        if asked_result.outcome is not None:
            return Result("no_data", code=asked_result.outcome.code)
        return Result("rows", rows=compare.governed(question, asked_result.columns, rows,
                                                    members))
    return Result("no_figures", code=getattr(asked_result, "code", None) or failure)
