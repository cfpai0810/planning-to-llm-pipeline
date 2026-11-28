"""The arms and the plans (the reviewer's Phase 4 brief, 4c and 4.8).

One table, ARMS: each arm's system (governed, baseline or narration), model, effort, repeats
and, for narration, the system text. The cells of a plan run in a fixed order: arm, then
question, then repeat. The questions of an arm:
- governed: all 40;
- baseline: the 36 asked by the group controller (the role questions are left out, as the
  arms table and section 5 count them);
- narration: the 29 answerable questions, each narrated from its golden specification.

The two plans:
- full: every arm: 200 + 180 + 200 + 200 + 200 cells, and 4 narration arms of 29 times 3;
- pilot: one question per group and one repeat on each of the five arms that ask, and two
  questions on each narration arm. The pilot's questions are each group's first; for G6 that
  is G6-01, which is not a role question, so the baseline asks it too: 5 arms of 6 questions
  and 4 of 2, 38 calls.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import config
from evaluation import golden as goldens

SYSTEMS = ("governed", "baseline", "narration")
PLANS = ("pilot", "full")
NARRATION_TEXTS = ("current", "l1")


@dataclass(frozen=True)
class Arm:
    name: str
    system: str                    # one of SYSTEMS
    model: str
    effort: str
    repeats: int
    narration_text: Optional[str] = None     # current or l1, for a narration arm


ARMS = (
    Arm("governed_sonnet_medium", "governed", config.MODEL, "medium", 5),
    Arm("baseline_sonnet_medium", "baseline", config.MODEL, "medium", 5),
    Arm("governed_haiku_medium", "governed", config.COMPARISON_MODEL, "medium", 5),
    Arm("governed_sonnet_low", "governed", config.MODEL, "low", 5),
    Arm("governed_sonnet_high", "governed", config.MODEL, "high", 5),
    Arm("narration_current_medium", "narration", config.MODEL, "medium", 3, "current"),
    Arm("narration_l1_medium", "narration", config.MODEL, "medium", 3, "l1"),
    Arm("narration_current_low", "narration", config.MODEL, "low", 3, "current"),
    Arm("narration_l1_low", "narration", config.MODEL, "low", 3, "l1"),
)
BY_NAME = {arm.name: arm for arm in ARMS}
GOVERNED, BASELINE = "governed_sonnet_medium", "baseline_sonnet_medium"
PILOT_NARRATED = 2                 # questions on each narration arm in the pilot


@dataclass(frozen=True)
class Cell:
    arm: str
    question: str                  # the golden question's id
    repeat: int                    # counted from 1

    def key(self) -> tuple:
        return (self.arm, self.question, self.repeat)


def questions_of(arm: Arm, golden: dict) -> list:
    """The ids of the questions an arm asks, in the golden file's order."""
    if arm.system == "governed":
        chosen = golden["questions"]
    elif arm.system == "baseline":
        chosen = goldens.paired(golden)
    else:
        chosen = goldens.answerable(golden)
    return [q["id"] for q in chosen]


def _pilot_questions(arm: Arm, golden: dict) -> list:
    asked = questions_of(arm, golden)
    if arm.system == "narration":
        return asked[:PILOT_NARRATED]
    first = []
    for group in goldens.GROUPS:
        ids = [i for i in asked if i.startswith(group + "-")]
        first.append(ids[0])
    return first


def cells(plan: str, golden: dict, arms: Optional[tuple] = None) -> list:
    """Every cell of the plan, in the order they run; of the arms named alone, when arms is
    given (the dry runs ask the two main arms)."""
    if plan not in PLANS:
        raise ValueError(f"the plan is one of {', '.join(PLANS)}")
    found = []
    for arm in ARMS:
        if arms is not None and arm.name not in arms:
            continue
        if plan == "pilot":
            found += [Cell(arm.name, q, 1) for q in _pilot_questions(arm, golden)]
        else:
            found += [Cell(arm.name, q, r) for q in questions_of(arm, golden)
                      for r in range(1, arm.repeats + 1)]
    return found


def calls_per_cell(arm: Arm) -> int:
    """Model calls one cell makes when nothing fails: the governed path narrates with the
    template, so every arm makes one."""
    return 1
