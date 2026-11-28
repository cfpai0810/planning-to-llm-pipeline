"""The runner (the reviewer's Phase 4 brief, 4.4 and 4.6): every cell of a plan, one at a time,
in the plan's order, each written to the results file as it finishes.

Resume. A results file that exists is verified first, and resumed only when its header is the
one this run would write, apart from its date: the same plan, head and pins. Its cells are
skipped, and their cost counts towards the cap.

API failures:
- rate_limited and service_unavailable: the harness waits 30, then 60, then 120 seconds, or the
  retry-after the API sent when that is larger, and asks the cell again: at most three more
  attempts, each recorded in the cell's waits. A cell whose last attempt fails so is
  not_scored. The waits go through a sleep seam, so a test does not wait.
- key_rejected, key_forbidden, billing_problem, model_not_found and bad_request: the run stops
  (Stopped), with the API's own message when it sent one; the cell is not written.
Cost: each call's tokens at evaluation/prices.py's prices. Before each cell, once the running
cost passes the cap, the run stops (CapReached).

The client the cells are given is Watched: each messages.create that model_call makes is
passed to the client unchanged, and an exception passing back is noted, for its retry-after
header and the API's own message, and raised again. Watched makes no call of its own;
src/model_call.py stays the one place a request is built and sent.

The three kinds of cell:
- governed: ask.ask(..., narrate="template", model=..., effort=...), the whole audit record
  kept with each call's request id set to null;
- baseline: evaluation/baseline.ask, on the question's pair;
- narration: the golden specification answered through session.answer, with no specification
  call, then narration.narrate(..., mode="model", system=..., model=..., effort=...).
"""

from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Callable, Optional

from evaluation import baseline as baselines
from evaluation import classify, compare, pairs, prices, results
from evaluation import golden as goldens
from evaluation import plan as plans
from src import ask as asking
from src import audit, errors, narration, roles

WAITS = (30, 60, 120)
RETRIED = (errors.RATE_LIMITED, errors.SERVICE_UNAVAILABLE)
STOPS = (errors.KEY_REJECTED, errors.KEY_FORBIDDEN, errors.BILLING_PROBLEM,
         errors.MODEL_NOT_FOUND, errors.BAD_REQUEST)
L1_SENTENCE = ("Write each direction word in brackets straight after its number, as in -2.3 "
               "percentage points (adverse).")
SYSTEM_L1 = narration.SYSTEM + " " + L1_SENTENCE
UNNAMED = "has no figure name in its clause."
MAX_MESSAGE = 300


class Stopped(Exception):
    """The run stopped on an API failure no wait gets past."""

    def __init__(self, code: str, said: Optional[str]):
        self.code, self.said = code, said
        super().__init__(errors.line(code))


class CapReached(Exception):
    """The running cost passed the cap before a cell."""


class ResumeRefused(Exception):
    """A results file that cannot be resumed by this run."""


class Watched:
    """The client as the cells hand it to model_call (see the module's notes)."""

    def __init__(self, client):
        self._client = client
        self.calls = 0
        self.last_error: Optional[BaseException] = None
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **request):
        self.calls += 1
        self.last_error = None
        try:
            return self._client.messages.create(**request)
        except Exception as exc:
            self.last_error = exc
            raise

    def retry_after(self) -> float:
        """The retry-after seconds of the last failure's response; 0 when it sent none, or
        sent no finite positive number of seconds."""
        response = getattr(self.last_error, "response", None)
        headers = getattr(response, "headers", None)
        try:
            value = float(headers.get("retry-after")) if headers is not None else 0.0
        except (TypeError, ValueError):
            return 0.0
        return value if math.isfinite(value) and value > 0 else 0.0   # never inf or nan

    def said(self) -> Optional[str]:
        """The API's own message of the last failure, on one line, or None. A message that
        holds what looks like a request id or a key is not passed on."""
        body = getattr(self.last_error, "body", None)
        error = body.get("error") if isinstance(body, dict) else None
        text = error.get("message") if isinstance(error, dict) else None
        if not isinstance(text, str):
            return None
        text = " ".join(text.split())[:MAX_MESSAGE]
        if not text or "req_" in text or "sk-" in text or not text.isprintable():
            return None
        return text


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class Setup:
    golden: dict
    sessions: dict                 # {pair: a promoted Session}
    client: object                 # the client, before it is watched
    path: Path                     # the results file
    header: dict                   # the header this run writes, or resumes under
    request_ids: Optional[Path] = None
    max_cost: Optional[Decimal] = None
    sleep: Callable[[float], None] = time.sleep
    now: Callable[[], str] = utc_now
    timeout: float = baselines.TIMEOUT
    arms: Optional[tuple] = None   # the arms run, by name; None for every arm of the plan
    texts: dict = field(default_factory=dict)   # baseline texts by pair; filled by run()


@dataclass(frozen=True)
class Ran:
    written: int                   # cells written by this run
    skipped: int                   # cells found done in the file
    cost: Decimal                  # the running cost, the file's cells included
    calls: int                     # model calls this run made


def cost_of(calls: list) -> Decimal:
    return sum((prices.call_cost(c["model"], c["input_tokens"], c["output_tokens"])
                for c in calls), Decimal(0))


# == One attempt of each kind ====================================================================

class _Kept:
    def __init__(self):
        self.records = []

    def write(self, record) -> None:
        self.records.append(record)


def _subject(given) -> str:
    return results.sha256_text(audit.canonical(given))


def _governed(setup, client, arm, q, members) -> tuple:
    """(the failure code to act on or None, the cell's fields, the request ids)."""
    seam = _Kept()
    s = setup.sessions[q["pair"]]
    asked = asking.ask(client, s, pairs.role_of(q), q["question"], audit=seam,
                       narrate="template", model=arm.model, effort=arm.effort)
    record = seam.records[-1]
    result = classify.governed_result(q, asked.result, asked.failure, members)
    accept = q.get("accept_governed")
    subject = record["specification"] if record["specification"] is not None else {
        "refusal": record["outcome"]}
    fields = {"class": classify.classify(q, result, accept), "subject_sha256": _subject(subject),
              "record": results.without_request_ids(record), "outcome": record["outcome"],
              "calls": [results.call_entry(c) for c in record["calls"]]}
    ids = [(c["purpose"], c["request_id"]) for c in record["calls"]]
    return asked.failure, fields, ids


def _text_rows(rows) -> list:
    return [[None if v is None else (format(v, "f") if isinstance(v, Decimal) else str(v))
             for v in row] for row in rows]


def _baseline(setup, client, arm, q, members) -> tuple:
    s = setup.sessions[q["pair"]]
    asked = baselines.ask(client, s, q["question"], system=setup.texts[q["pair"]],
                          model=arm.model, effort=arm.effort, timeout=setup.timeout)
    failure = asked.call.code
    if asked.outcome in ("rows", "empty_result"):
        found = compare.baseline(q, asked.rows, members) if asked.outcome == "rows" else None
        result = classify.Result("rows", rows=found) if asked.outcome == "rows" else \
            classify.Result("empty_result")
    else:
        result = classify.Result("no_figures", code=asked.outcome)
    text_rows = None if asked.rows is None else _text_rows(asked.rows)
    subject = asked.sql if asked.sql is not None else audit.canonical(
        {"refusal": asked.reason or asked.outcome})
    entry = {"purpose": "baseline", **asked.call.audit_record()}
    fields = {"class": classify.classify(q, result, q.get("accept_baseline")),
              "subject_sha256": results.sha256_text(subject), "sql": asked.sql,
              "guard": asked.verdict, "outcome": asked.outcome, "rows": text_rows,
              "rows_sha256": None if text_rows is None else _subject(text_rows),
              "calls": [results.call_entry(entry)]}
    return failure, fields, [("baseline", asked.call.request_id)]


def narration_state(narrated) -> str:
    if narrated.mode_shown == "model":
        return "shown"
    return "withheld" if narrated.failure is None else "unavailable"


def _narration(setup, client, arm, q, members) -> tuple:
    s = setup.sessions[q["pair"]]
    role = pairs.role_of(q)
    answer = s.answer(q["specification"], role)
    system = narration.SYSTEM if arm.narration_text == "current" else SYSTEM_L1
    narrated = narration.narrate(client, answer, s.registry(), roles.members_for(role, s), role,
                                 mode="model", asks_for_a_cause=q["asks_for_a_cause"],
                                 system=system, model=arm.model, effort=arm.effort)
    flags = narrated.record()["flags"]
    by_kind: dict = {}
    for flag in flags:
        by_kind[flag["kind"]] = by_kind.get(flag["kind"], 0) + 1
    state = narration_state(narrated)
    calls = [] if narrated.call is None else [
        results.call_entry({"purpose": "narration", **narrated.call.audit_record()})]
    fields = {"class": state, "outcome": narrated.failure,
              "narration": {"mode_shown": narrated.mode_shown, "state": state,
                            "flags_by_kind": dict(sorted(by_kind.items())),
                            "unnamed_flags": sum(f["reason"].endswith(UNNAMED) for f in flags),
                            "text_shown": narrated.text, "model_text": narrated.model_text,
                            "failure": narrated.failure},
              "calls": calls}
    ids = [] if narrated.call is None else [("narration", narrated.call.request_id)]
    return narrated.failure, fields, ids


KINDS = {"governed": _governed, "baseline": _baseline, "narration": _narration}
EMPTY = {"class": None, "subject_sha256": None, "record": None, "sql": None, "guard": None,
         "outcome": None, "rows": None, "rows_sha256": None, "narration": None, "calls": []}


# == A cell, with its waits =======================================================================

def _cell(setup, client: Watched, cell: plans.Cell, golden_by_id: dict) -> tuple:
    """(the cell's line, the request ids) after its attempts; Stopped on a stop code."""
    arm = plans.BY_NAME[cell.arm]
    q = golden_by_id[cell.question]
    members = setup.golden["members"][q["pair"]]
    waits = []
    for attempt in range(1, len(WAITS) + 2):
        failure, fields, ids = KINDS[arm.system](setup, client, arm, q, members)
        if failure in STOPS:
            raise Stopped(failure, client.said())
        if failure in RETRIED and attempt <= len(WAITS):
            seconds = max(float(WAITS[attempt - 1]), client.retry_after())
            waits.append({"attempt": attempt, "code": failure, "seconds": seconds})
            setup.sleep(seconds)
            continue
        if failure in RETRIED:
            fields = {**fields, "class": "not_scored"}
        body = {**EMPTY, **fields, "kind": "cell", "arm": cell.arm, "question": cell.question,
                "repeat": cell.repeat, "attempt": attempt, "waits": waits,
                "time": setup.now()}
        return body, [(attempt, purpose, rid) for purpose, rid in ids]
    raise AssertionError("unreachable")


# == The run ======================================================================================

def _resumed(setup) -> tuple:
    """(the keys of the cells done, their cost) of an existing results file; ResumeRefused
    when it does not verify or its header is not this run's."""
    if not setup.path.exists():
        return set(), Decimal(0)
    verified = results.verify(setup.path)
    if not verified.ok:
        raise ResumeRefused(f"{setup.path.name} does not verify, so it is not resumed.")
    then = {k: v for k, v in verified.header.items() if k not in ("date", results.HASH_FIELD)}
    now = {k: v for k, v in setup.header.items() if k != "date"}
    if then != now:
        raise ResumeRefused(f"{setup.path.name} was written by another plan or other pins, so "
                            "it is not resumed.")
    done = {(c["arm"], c["question"], c["repeat"]) for c in verified.cells}
    return done, sum((cost_of(c["calls"]) for c in verified.cells), Decimal(0))


def _write_ids(setup, cell: plans.Cell, ids: list) -> None:
    if setup.request_ids is None:
        return
    with open(setup.request_ids, "a", encoding="utf-8", newline="\n") as file:
        for number, (attempt, purpose, rid) in enumerate(ids, start=1):
            file.write(json.dumps({"arm": cell.arm, "question": cell.question,
                                   "repeat": cell.repeat, "attempt": attempt, "call": number,
                                   "purpose": purpose, "request_id": rid},
                                  sort_keys=True) + "\n")


def run(plan_name: str, setup: Setup) -> Ran:
    """Runs (or resumes) the plan's cells; Stopped, CapReached or ResumeRefused end it early,
    with every finished cell written."""
    golden_by_id = goldens.by_id(setup.golden)
    done, spent = _resumed(setup)
    if not setup.path.exists():
        results.append(setup.path, setup.header)
    setup.texts = {pair: baselines.system_text(s) for pair, s in setup.sessions.items()}
    client = Watched(setup.client)
    written = skipped = 0
    for cell in plans.cells(plan_name, setup.golden, setup.arms):
        if cell.key() in done:
            skipped += 1
            continue
        if setup.max_cost is not None and spent > setup.max_cost:
            raise CapReached(f"The running cost, {spent:.4f} US dollars, passed the cap of "
                             f"{setup.max_cost} before the cell {cell.arm} {cell.question} "
                             f"repeat {cell.repeat}.")
        body, ids = _cell(setup, client, cell, golden_by_id)
        results.append(setup.path, body)
        _write_ids(setup, cell, ids)
        spent += cost_of(body["calls"])
        written += 1
    return Ran(written, skipped, spent, client.calls)
