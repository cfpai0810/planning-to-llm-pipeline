"""The live entry (the reviewer's Phase 4 brief, 4.8):

    python -m evaluation run --plan pilot --results <file> --expect-head <sha>
    python -m evaluation run --plan full --results <file> --pilot <pilot file>
                             --expect-head <sha> [--max-cost-usd 30]

Before anything is sent it checks, and stops on any difference:
- the key: ANTHROPIC_API_KEY alone, read here, never printed and in no file;
- the head commit: the one given by --expect-head, with a clean tree (a file in the repository
  cannot hold the hash of the commit that holds it, so the launcher gives it);
- the golden file's hash, against golden.sha256;
- the schemas, every system text (the poisoned pair's and L1's among them) and the SDK
  version, against evaluation/pins.py, on the two pairs built for the run.
Only then is the client made, by the one seam client_for(key): the address pinned to
BASE_URL whatever ANTHROPIC_BASE_URL says, max_retries=0 and a timeout of TIMEOUT seconds.
Tests replace the seam.

pilot: one question per group and one repeat on each arm, two questions on each narration
arm: 38 calls. It prints the tokens it measured and the projected cost of full: each arm's
mean cost per call in the pilot, times the calls full makes on that arm.
full: every arm. It reads the pilot's results file first, and starts only when the pilot's
projection is within --max-cost-usd; otherwise it prints the projection and stops, before
anything is sent. During the run it stops before a cell once the running cost passes the cap.

A results file that exists is resumed (evaluation/runner.py). The request ids go to the side
file beside it, <results>.request_ids.jsonl, which stays outside the repository. What this
prints is fixed sentences filled with figures: never a key, a request id or a model's text.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Callable, Optional

from evaluation import golden as goldens
from evaluation import pairs, pins, prices, results, runner
from evaluation import plan as plans

ROOT = Path(__file__).resolve().parent.parent
BASE_URL = "https://api.anthropic.com"
TIMEOUT = 120.0
MAX_COST = Decimal("30")
NO_KEY = ("run: ANTHROPIC_API_KEY is not set, so nothing was built and nothing was sent. The "
          "launcher asks for the key at a hidden prompt.")
PREFIX = "p7_evaluation_"


def client_for(key: str):
    """The one client of the live run: the pinned address, no retry by the SDK, 120 seconds."""
    import anthropic
    return anthropic.Anthropic(api_key=key, base_url=BASE_URL, max_retries=0, timeout=TIMEOUT)


def head_and_clean(root: Path = ROOT) -> tuple:
    """(the head commit, whether the tree is clean: no change and no file deleted)."""
    def git(*args) -> str:
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                              check=True).stdout
    head = git("rev-parse", "HEAD").strip()
    clean = git("status", "--porcelain") == "" and git("ls-files", "--deleted") == ""
    return head, clean


class Refused(Exception):
    """The run does not start, or stops: one line for the console, and the exit code."""

    def __init__(self, line: str, code: int = 1):
        self.code = code
        super().__init__(line)


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def projection(pilot_cells: list, golden: dict) -> dict:
    """{arm: projected US dollars of full}, from each arm's mean cost per call in the pilot."""
    full = plans.cells("full", golden)
    found = {}
    for arm in plans.ARMS:
        calls = [c for cell in pilot_cells if cell["arm"] == arm.name for c in cell["calls"]
                 if c["input_tokens"] is not None]          # a failed call has no usage
        if not calls:
            raise Refused(f"run: the pilot holds no measured call on {arm.name}, so full is not "
                          "projected and nothing was sent.")
        mean = runner.cost_of(calls) / len(calls)
        found[arm.name] = mean * sum(plans.calls_per_cell(arm) for c in full
                                     if c.arm == arm.name)
    return found


def _tokens_lines(cells: list) -> list:
    lines = []
    for arm in plans.ARMS:
        calls = [c for cell in cells if cell["arm"] == arm.name for c in cell["calls"]
                 if c["input_tokens"] is not None]          # a failed call has no usage
        lines.append(f"  {arm.name}: {len(calls)} measured calls, "
                     f"{sum(c['input_tokens'] or 0 for c in calls)} input tokens, "
                     f"{sum(c['output_tokens'] or 0 for c in calls)} output tokens")
    return lines


def _projection_lines(projected: dict, cap: Decimal) -> list:
    total = sum(projected.values(), Decimal(0))
    lines = ["Projected cost of full, by arm:"]
    lines += [f"  {name}: {amount:.2f} US dollars" for name, amount in projected.items()]
    lines.append(f"Projected cost of full: {total:.2f} US dollars, at the prices read on "
                 f"{prices.READ}; the cap is {cap} US dollars.")
    return lines


def _pilot_cells(path: Optional[Path], header: dict) -> list:
    if path is None:
        raise Refused("run: --plan full needs --pilot, the pilot's results file; nothing was "
                      "sent.", 2)
    if not path.is_file():
        raise Refused(f"run: {path.name}: there is no such file; nothing was sent.")
    verified = results.verify(path)
    if not verified.ok:
        raise Refused(f"run: the pilot's file {path.name} does not verify; nothing was sent.")
    then = {k: v for k, v in verified.header.items()
            if k not in ("date", "plan", results.HASH_FIELD)}
    now = {k: v for k, v in header.items() if k not in ("date", "plan")}
    if verified.header["plan"] != "pilot" or then != now:
        raise Refused(f"run: {path.name} is not a pilot of this head and these pins; nothing "
                      "was sent.")
    return list(verified.cells)


def run(plan: str, results_path: Path, *, expect_head: str, max_cost: Decimal = MAX_COST,
        pilot: Optional[Path] = None, say: Callable[[str], None] = print,
        sleep: Optional[Callable] = None, environ=os.environ) -> int:
    """The live run: the checks, then the plan. Returns the exit code."""
    key = environ.get("ANTHROPIC_API_KEY", "")
    if not key.strip():
        say(NO_KEY)
        return 1
    try:
        try:
            head, clean = head_and_clean()
        except (OSError, subprocess.CalledProcessError):
            raise Refused("run: git could not read the head and the tree; nothing was built "
                          "and nothing was sent.") from None
        if not Path(results_path).parent.is_dir() or Path(results_path).is_dir():
            raise Refused("run: the results file's folder does not exist, or the results path "
                          "is a folder; nothing was built and nothing was sent.")
        if head != expect_head or not clean:
            raise Refused("run: the head is not the one given by --expect-head, or the tree is "
                          "not clean; nothing was built and nothing was sent.")
        try:
            golden = goldens.load()
        except goldens.GoldenChanged:
            raise Refused("run: golden.json does not have its frozen hash; nothing was "
                          "sent.") from None
        folder = Path(tempfile.mkdtemp(prefix=PREFIX))
        try:
            return _built_and_run(plan, results_path, folder, golden, head, key, max_cost,
                                  pilot, say, sleep)
        finally:
            pairs.remove(folder)
    except Refused as refused:
        say(str(refused))
        return refused.code


def open_pairs(folder: Path):
    """The run's two pairs, their templates built in folder and each promoted in a session of
    its own: the seam the tests replace with pairs built once."""
    sample = pairs.sample_template(folder)
    poisoned, _ = pairs.poisoned_template(folder)
    return pairs.open_pairs({"sample": sample, "poisoned": poisoned}, folder / "sessions")


def _built_and_run(plan, results_path, folder, golden, head, key, max_cost, pilot, say,
                   sleep) -> int:
    opened = open_pairs(folder)
    try:
        found = pins.hashes(opened.sessions)
        differ = pins.differences(found)
        if differ:
            raise Refused("run: a pin differs, so nothing was sent: " + "; ".join(differ))
        header = pins.header(plan, head, goldens.file_sha256(), found,
                             opened.sessions["sample"].registry(), _today())
        if plan == "full":
            projected = projection(_pilot_cells(pilot, header), golden)
            total = sum(projected.values(), Decimal(0))
            if total > max_cost:
                for line in _projection_lines(projected, max_cost):
                    say(line)
                raise Refused("run: the projected cost of full is over the cap, so full did "
                              "not start; nothing was sent.")
        setup = runner.Setup(golden=golden, sessions=opened.sessions, client=client_for(key),
                             path=results_path, header=header,
                             request_ids=Path(str(results_path) + results.REQUEST_IDS_SUFFIX),
                             max_cost=max_cost,
                             **({} if sleep is None else {"sleep": sleep}))
        try:
            ran = runner.run(plan, setup)
        except runner.Stopped as stopped:
            said = f' The API said: "{stopped.said}".' if stopped.said else ""
            raise Refused(f"run: stopped: {stopped}.{said} The cells before it are kept; run "
                          "again to resume.")
        except runner.CapReached as reached:
            raise Refused(f"run: stopped: {reached} The cells before it are kept.")
        except runner.ResumeRefused as refused:
            raise Refused(f"run: {refused} Nothing was sent.")
        say(f"run: {plan}: {ran.written} cells written, {ran.skipped} found done, {ran.calls} "
            f"calls; running cost {ran.cost:.4f} US dollars.")
        if plan == "pilot":
            cells = list(results.read(results_path).cells)
            say("Measured tokens by arm:")
            for line in _tokens_lines(cells):
                say(line)
            for line in _projection_lines(projection(cells, golden), max_cost):
                say(line)
        return 0
    finally:
        opened.close()
