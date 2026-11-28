"""The statistics (the reviewer's Phase 4 brief, 4.7), with the standard library alone.

Per question and arm, over its repeats:
- correct: every repeat is correct or correct_refusal;
- silent wrong: any repeat is silent_wrong;
- stable: every repeat has the same class.

The Wilson 95% interval for k of n questions, z = 1.959963984540054, printed as a percentage
with one decimal, rounded half away from zero; at 0 of n the lower bound and at n of n the
upper bound are exactly 0% and 100%.

The paired comparison: the exact McNemar test on question-level correct between the governed
and the baseline arms, over the questions both are asked. b counts the questions the governed
arm gets correct and the baseline not, c the other way. The two-sided p is
min(1, 2 times the sum over i from 0 to min(b, c) of C(b + c, i), over 2 to the power b + c),
and 1 when b + c is 0; it is printed to two significant figures (%.2g). Five repeats of one
question are not independent trials, so every interval is over questions, never over cells.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from math import comb, sqrt

Z = 1.959963984540054
METHOD = "Wilson 95%, over questions"
GOOD = ("correct", "correct_refusal")
SIGNIFICANCE = 0.05
NOT_SIGNIFICANT = "not significant at the 5% level"


def wilson(k: int, n: int, z: float = Z) -> tuple:
    """The Wilson score interval for k of n, as fractions from 0 to 1."""
    for count in (k, n):
        if isinstance(count, bool) or not isinstance(count, int):
            raise TypeError("counts are whole numbers")
    if n <= 0 or not 0 <= k <= n:
        raise ValueError(f"{k} of {n} is not a possible count")
    p = k / n
    z2 = z * z
    centre = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = z * sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    lower = 0.0 if k == 0 else max(0.0, centre - half)
    upper = 1.0 if k == n else min(1.0, centre + half)
    return lower, upper


def percent(fraction: float) -> str:
    """A fraction as a percentage with one decimal, rounded half away from zero."""
    return str((Decimal(repr(float(fraction))) * 100).quantize(Decimal("0.1"),
                                                               rounding=ROUND_HALF_UP))


def interval_text(k: int, n: int) -> str:
    """"91.2% to 100.0%"."""
    lower, upper = wilson(k, n)
    return f"{percent(lower)}% to {percent(upper)}%"


def mcnemar(b: int, c: int) -> float:
    """The exact two-sided McNemar p for b and c discordant questions."""
    if b < 0 or c < 0:
        raise ValueError("counts are not negative")
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(comb(n, i) for i in range(min(b, c) + 1))
    return float(min(Fraction(1), Fraction(2 * tail, 2 ** n)))


def p_text(p: float) -> str:
    """p to two significant figures."""
    return "%.2g" % p


def per_question(classes: list) -> dict:
    """correct, silent wrong and stable for one question's repeats, given their classes."""
    return {"correct": bool(classes) and all(c in GOOD for c in classes),
            "silent_wrong": any(c == "silent_wrong" for c in classes),
            "stable": len(set(classes)) == 1}


def arm_figures(by_question: dict) -> dict:
    """An arm's figures from {question id: [the class of each repeat]}: the counts of
    questions correct, silent wrong and stable, each with its interval, and the unstable
    questions by id, in the order given."""
    n = len(by_question)
    each = {q: per_question(c) for q, c in by_question.items()}
    k = {name: sum(v[name] for v in each.values())
         for name in ("correct", "silent_wrong", "stable")}
    return {"questions": n,
            **{name: {"k": k[name], "interval": interval_text(k[name], n)} for name in k},
            "unstable": [q for q, v in each.items() if not v["stable"]]}


def paired(governed: dict, baseline: dict) -> dict:
    """b, c and p over the questions both arms hold, from {question id: [classes]} each."""
    both = [q for q in governed if q in baseline]
    good_g = {q: per_question(governed[q])["correct"] for q in both}
    good_b = {q: per_question(baseline[q])["correct"] for q in both}
    b = sum(good_g[q] and not good_b[q] for q in both)
    c = sum(good_b[q] and not good_g[q] for q in both)
    p = mcnemar(b, c)
    return {"questions": len(both), "b": b, "c": c, "p": p_text(p),
            "significant": p < SIGNIFICANCE}
