"""The scores of a results file (the reviewer's Phase 4 brief, 4.7 and 4.9), from the results
file, the golden file and the adjudication log, and nothing else.

Each cell's class is its own, or an adjudication's decision when one applies. For each
governed or baseline arm, over the questions it holds cells for: the questions correct, silent
wrong and stable, each with its Wilson interval; the cells by class; the unstable questions by
id. The paired comparison, governed_sonnet_medium against baseline_sonnet_medium, is over the
questions both hold, which in the full plan are the 36 asked by the group controller. The role
questions are shown apart. For each narration arm: its cells shown, withheld and unavailable,
its flags by kind, the flags with no figure name in their clause, and its mean output tokens.
For every arm: its calls, mean input and output tokens per call, and its cost.

Phase 4e (the reviewer's verdict of 29 November):
- F4-2: COVERAGE_QUESTIONS are the answerable questions that compare one version with another
  and whose governed answer carries a gap (tests/test_golden.py computes them from both
  pairs). The paired comparison is also given over the questions without them.
- F4-3: for each governed arm, in how many of its repeats the question that asks for a cause
  was marked so: k counts the cells whose audit record holds asks_for_a_cause true; a cell
  with no record or no flag counts in n alone.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from evaluation import adjudication, classify, prices, stats
from evaluation import golden as goldens
from evaluation import plan as plans

NARRATION_STATES = ("shown", "withheld", "unavailable", "not_scored")
COVERAGE_QUESTIONS = ("G2-01", "G2-03", "G2-04", "G6-01")


def class_of(cell: dict, entries: list) -> str:
    decision = adjudication.decided(cell, entries)
    return cell["class"] if decision is None else decision


def _by_question(cells: list, entries: list) -> dict:
    """{question id: [the class of each repeat, in repeat order]}, in the order met."""
    found: dict = {}
    for cell in sorted(cells, key=lambda c: c["repeat"]):
        found.setdefault(cell["question"], []).append(class_of(cell, entries))
    order = list(dict.fromkeys(c["question"] for c in cells))
    return {q: found[q] for q in order}


def _mean(total: int, n: int) -> str:
    if n == 0:
        return "0"
    return str((Decimal(total) / n).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _money(amount: Decimal) -> str:
    return str(amount.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


def _cause(cells: list, golden: dict):
    """{question, k, n} for the question that asks for a cause, or None with no cell of it."""
    for q in (q for q in goldens.answerable(golden) if q["asks_for_a_cause"]):
        asked = [c for c in cells if c["question"] == q["id"]]
        if asked:
            k = sum(bool(c["record"]) and c["record"].get("asks_for_a_cause") is True
                    for c in asked)
            return {"question": q["id"], "k": k, "n": len(asked)}
    return None


def _usage(cells: list) -> dict:
    calls = [c for cell in cells for c in cell["calls"]]
    spent = sum((prices.call_cost(c["model"], c["input_tokens"], c["output_tokens"])
                 for c in calls), Decimal(0))
    return {"calls": len(calls),
            "mean_input_tokens": _mean(sum(c["input_tokens"] or 0 for c in calls), len(calls)),
            "mean_output_tokens": _mean(sum(c["output_tokens"] or 0 for c in calls),
                                        len(calls)),
            "cost_usd": _money(spent),
            "cost_per_call_usd": _money(spent / len(calls)) if calls else _money(Decimal(0))}


def scores(header: dict, cells: list, golden: dict, entries: list) -> dict:
    """Every figure the report prints, as text and counts."""
    by_arm: dict = {}
    for cell in cells:
        by_arm.setdefault(cell["arm"], []).append(cell)
    role_ids = [q["id"] for q in goldens.role_questions(golden)]
    arms = []
    for given in header["arms"]:
        name = given["name"]
        mine = by_arm.get(name, [])
        entry = {"name": name, "system": given["system"], "model": given["model"],
                 "effort": given["effort"], "repeats": given["repeats"],
                 "cells": len(mine), "usage": _usage(mine)}
        if given["system"] == "narration":
            entry["states"] = {s: sum(c["class"] == s for c in mine) for s in NARRATION_STATES}
            kinds: dict = {}
            for c in mine:
                for kind, n in (c["narration"] or {}).get("flags_by_kind", {}).items():
                    kinds[kind] = kinds.get(kind, 0) + n
            entry["flags_by_kind"] = dict(sorted(kinds.items()))
            entry["unnamed_flags"] = sum((c["narration"] or {}).get("unnamed_flags", 0)
                                         for c in mine)
            entry["mean_output_tokens"] = entry["usage"]["mean_output_tokens"]
        else:
            questions = _by_question(mine, entries)
            entry["figures"] = stats.arm_figures(questions) if questions else None
            entry["classes"] = {k: sum(class_of(c, entries) == k for c in mine)
                                for k in classify.CLASSES}
            entry["role"] = {q: questions[q] for q in role_ids if q in questions}
            entry["cause"] = _cause(mine, golden) if given["system"] == "governed" else None
        arms.append(entry)
    paired = without = None
    governed = _by_question(by_arm.get(plans.GOVERNED, []), entries)
    base = _by_question(by_arm.get(plans.BASELINE, []), entries)
    if governed and base:
        paired = stats.paired(governed, base)
        without = stats.paired({q: v for q, v in governed.items()
                                if q not in COVERAGE_QUESTIONS}, base)
    total = sum((prices.call_cost(c["model"], c["input_tokens"], c["output_tokens"])
                 for cell in cells for c in cell["calls"]), Decimal(0))
    unclassified = [{"arm": c["arm"], "question": c["question"], "repeat": c["repeat"],
                     "subject_sha256": c["subject_sha256"]} for c in cells
                    if c["class"] in classify.CLASSES and class_of(c, entries) == "unclassified"]
    return {"arms": arms, "paired": paired, "paired_without_coverage": without,
            "cost_usd": _money(total),
            "adjudications": list(entries), "unclassified": unclassified}
