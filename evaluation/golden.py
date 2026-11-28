"""The golden set, read and checked (the reviewer's Phase 4 brief, 4b), with the standard library
alone, so the harness runs on the runtime requirements.

load() reads evaluation/golden.json and refuses it unless its SHA-256 is the one in
evaluation/golden.sha256: the file is frozen (freeze_log.md). The helpers name the sets the
statistics use: the answerable questions, the refusals, the role questions, and the 36
questions of the paired comparison (every question asked by the group controller).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
GOLDEN = HERE / "golden.json"
PINNED = HERE / "golden.sha256"
GROUPS = ("G1", "G2", "G3", "G4", "G5", "G6")


class GoldenChanged(ValueError):
    """golden.json does not have the frozen hash."""


def file_sha256(path: Path = GOLDEN) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def pinned() -> str:
    """The frozen hash: the first word of golden.sha256."""
    return PINNED.read_text(encoding="utf-8").split()[0]


def load(path: Path = GOLDEN, expected: str | None = None) -> dict:
    """The golden set, after its hash is checked against the pin (or expected, when given)."""
    found = file_sha256(path)
    want = pinned() if expected is None else expected
    if found != want:
        raise GoldenChanged(f"{Path(path).name} has SHA-256 {found}, not the frozen {want}")
    return json.loads(Path(path).read_text(encoding="utf-8"))


def by_id(golden: dict) -> dict:
    return {q["id"]: q for q in golden["questions"]}


def is_role(question: dict) -> bool:
    """A question asked by an entity controller."""
    return question["role"]["name"] != "group_controller"


def answerable(golden: dict) -> list:
    return [q for q in golden["questions"] if q["expect"] == "answer"]


def refusals(golden: dict) -> list:
    return [q for q in golden["questions"] if q["expect"] == "refusal"]


def role_questions(golden: dict) -> list:
    return [q for q in golden["questions"] if is_role(q)]


def paired(golden: dict) -> list:
    """The questions both systems are asked: every one but the role questions."""
    return [q for q in golden["questions"] if not is_role(q)]
