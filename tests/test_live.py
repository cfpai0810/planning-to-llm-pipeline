"""Phase 4d: the live entry's runs with fakes (the reviewer's Phase 4 brief, 4.8), each a test,
with the client seam replaced by a recording fake and the two pairs built once for the module.

All accepted; a 429 on one cell then accepted (one wait recorded); 529 four times
(not_scored); a 401 and a 400 (stop); a resume after a stop at a known cell, ending with the
same file as an unbroken run apart from times and the records' run ids, which ask draws at
random; a projection over the cap (full does not start); the cap reached mid-run; a pin that
differs, no key, and another head (nothing sent); and ANTHROPIC_BASE_URL set to another
address, with the client still aimed at the pinned one.
"""

import json
import subprocess
import tempfile
from decimal import Decimal

import anthropic
import httpx
import pytest

from evaluation import __main__ as cli
from evaluation import live, pairs, pins, prices, results
from evaluation import plan as plans
from src import errors
from tests import evaluation_fakes, fakes

KEY = "stand-in"
HEAD = "0123456789abcdef0123456789abcdef01234567"


class Shared:
    """The module's pairs, handed to each run; closed by the fixture, not by the run."""

    def __init__(self, opened):
        self.sessions = opened.sessions

    def close(self):
        pass


@pytest.fixture(scope="module")
def opened(template, poisoned_template, tmp_path_factory):
    both = pairs.open_pairs({"sample": template, "poisoned": poisoned_template},
                            tmp_path_factory.mktemp("live_pairs"))
    yield both
    both.close()


class Run:
    def __init__(self, monkeypatch, tmp_path, opened):
        self.monkeypatch, self.tmp_path, self.opened = monkeypatch, tmp_path, opened
        self.made, self.built, self.said, self.sleeps = [], [], [], []
        monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))

    def __call__(self, respond=None, *, plan="pilot", key=KEY, cap="30", pilot=None,
                 path=None, head=(HEAD, True)):
        respond = respond or evaluation_fakes.Responder()

        def client_for(given):
            self.made.append(given)
            return fakes.FakeClient(respond=respond)

        def open_pairs(folder):
            self.built.append(folder)
            return Shared(self.opened)

        self.monkeypatch.setattr(live, "client_for", client_for)
        self.monkeypatch.setattr(live, "head_and_clean", head if callable(head) else (lambda: head))
        self.monkeypatch.setattr(live, "open_pairs", open_pairs)
        path = path or self.tmp_path / f"{plan}.jsonl"
        environ = {} if key is None else {"ANTHROPIC_API_KEY": key}
        code = live.run(plan, path, expect_head=HEAD, max_cost=Decimal(cap), pilot=pilot,
                        say=self.said.append, sleep=self.sleeps.append, environ=environ)
        return code, path


@pytest.fixture
def run(monkeypatch, tmp_path, opened):
    return Run(monkeypatch, tmp_path, opened)


def error(cls, status, message="stand-in failure", headers=None):
    return cls(message, response=httpx.Response(status, request=fakes.REQUEST,
                                                headers=headers or {}),
               body={"type": "error", "error": {"type": "error", "message": message}})


def at(numbers, make):
    return lambda number, request: make() if number in numbers else None


def cells_of(path):
    return list(results.read(path).cells)


def nothing_secret(said):
    text = "\n".join(said)
    assert KEY not in text and "req_" not in text


class TestTheFakeRuns:
    def test_all_accepted(self, run):
        code, path = run()
        assert code == 0 and results.verify(path).ok
        cells = cells_of(path)
        assert len(cells) == 38 and all(c["attempt"] == 1 and c["waits"] == [] for c in cells)
        assert run.made == [KEY] and len(run.built) == 1
        assert any(line.startswith("Projected cost of full:") for line in run.said)
        assert "Measured tokens by arm:" in run.said
        # Review pass 2: the projection's lines have a heading of their own.
        assert run.said.index("Projected cost of full, by arm:") == len(run.said) - 11
        nothing_secret(run.said)
        side = path.parent / (path.name + results.REQUEST_IDS_SUFFIX)
        assert len(side.read_text(encoding="utf-8").splitlines()) == 38
        assert b"req_" not in path.read_bytes()

    @pytest.mark.parametrize("retry_after, waited", [(None, 30.0), ("45", 45.0), ("5", 30.0)])
    def test_a_429_on_one_cell_then_accepted(self, run, retry_after, waited):
        headers = None if retry_after is None else {"retry-after": retry_after}
        code, path = run(evaluation_fakes.Responder(fail=at({3}, lambda: error(
            anthropic.RateLimitError, 429, "Slow down.", headers))))
        assert code == 0
        third = cells_of(path)[2]
        assert third["waits"] == [{"attempt": 1, "code": "rate_limited", "seconds": waited}]
        assert third["attempt"] == 2 and third["class"] != "not_scored"
        assert run.sleeps == [waited]

    def test_529_four_times_is_not_scored(self, run):
        code, path = run(evaluation_fakes.Responder(fail=at({1, 2, 3, 4}, lambda: error(
            anthropic.InternalServerError, 529, "Overloaded"))))
        assert code == 0
        first = cells_of(path)[0]
        assert first["class"] == "not_scored" and first["attempt"] == 4
        assert [w["seconds"] for w in first["waits"]] == [30.0, 60.0, 120.0]
        assert all(w["code"] == "service_unavailable" for w in first["waits"])
        assert sum(run.sleeps) == 210.0 and len(cells_of(path)) == 38
        # Review pass 2: the failed calls are not counted as measured.
        line = "  governed_sonnet_medium: 5 measured calls, 15000 input tokens, 1000 output tokens"
        assert line in run.said

    def test_a_401_stops_the_run(self, run):
        code, path = run(evaluation_fakes.Responder(fail=at({5}, lambda: error(
            anthropic.AuthenticationError, 401, "The key was not accepted."))))
        assert code == 1 and len(cells_of(path)) == 4
        assert errors.line(errors.KEY_REJECTED) in run.said[-1]
        # Review pass 2: the API's own message in quotation marks, then a full stop.
        assert 'The API said: "The key was not accepted.".' in run.said[-1]
        nothing_secret(run.said)

    def test_a_400_stops_the_run(self, run):
        code, path = run(evaluation_fakes.Responder(fail=at({5}, lambda: error(
            anthropic.BadRequestError, 400, "output_config: not accepted"))))
        assert code == 1 and len(cells_of(path)) == 4
        assert errors.line(errors.BAD_REQUEST) in run.said[-1]
        assert 'The API said: "output_config: not accepted". The cells' in run.said[-1]

    def test_a_resume_ends_with_the_file_of_an_unbroken_run(self, run, tmp_path):
        code, unbroken = run(path=tmp_path / "unbroken.jsonl")
        assert code == 0
        stopped = tmp_path / "stopped.jsonl"
        code, _ = run(evaluation_fakes.Responder(fail=at({10}, lambda: error(
            anthropic.AuthenticationError, 401))), path=stopped)
        assert code == 1 and len(cells_of(stopped)) == 9
        code, _ = run(path=stopped)
        assert code == 0 and any("29 cells written, 9 found done" in line for line in run.said)
        assert self._apart_from_times(stopped) == self._apart_from_times(unbroken)

    @staticmethod
    def _apart_from_times(path):
        lines = []
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = json.loads(raw)
            line.pop(results.HASH_FIELD)
            line.pop("time", None)
            line.pop("date", None)
            if line.get("record"):
                line["record"] = {k: v for k, v in line["record"].items()
                                  if k not in ("run_id", "at")}
            lines.append(line)
        return lines

    def test_a_projection_over_the_cap_stops_before_full(self, run, tmp_path):
        costly = evaluation_fakes.Responder(input_tokens=50_000, output_tokens=0)
        code, pilot = run(costly)
        assert code == 0
        run.made.clear()
        code, path = run(plan="full", pilot=pilot)
        assert code == 1 and run.made == [] and not path.exists()
        assert any(line.startswith("Projected cost of full:") for line in run.said)
        assert "over the cap" in run.said[-1]

    def test_full_needs_its_pilot(self, run):
        code, path = run(plan="full")
        assert code == 2 and run.made == [] and not path.exists()

    def test_the_cap_reached_mid_run(self, run):
        code, path = run(cap="0.0001")
        assert code == 1 and len(cells_of(path)) == 1
        assert "passed the cap" in run.said[-1]

    def test_a_pin_that_differs_sends_nothing(self, run, monkeypatch):
        monkeypatch.setitem(pins.PINNED["system_sha256"], "narration_l1", "0" * 64)
        code, path = run()
        assert code == 1 and run.made == [] and not path.exists()
        assert "a pin differs" in run.said[-1] and "narration_l1" in run.said[-1]

    def test_no_key_sends_nothing(self, run):
        for key in (None, "", "  \t"):
            code, path = run(key=key)
            assert code == 1 and run.said[-1] == live.NO_KEY
        assert run.made == [] and run.built == []

    @pytest.mark.parametrize("head", [("f" * 40, True), (HEAD, False)])
    def test_another_head_or_a_dirty_tree_sends_nothing(self, run, head):
        code, path = run(head=head)
        assert code == 1 and run.made == [] and run.built == [] and not path.exists()

    def test_a_results_path_with_no_folder_sends_nothing(self, run, tmp_path):
        # Review pass 2: a refusal in one line, before anything is built.
        for path in (tmp_path / "missing" / "r.jsonl", tmp_path):
            code, _ = run(path=path)
            assert code == 1 and "results file's folder" in run.said[-1]
        assert run.made == [] and run.built == []

    def test_a_git_that_fails_sends_nothing(self, run):
        # Git that cannot read the head is a refusal, never a traceback.
        def broken():
            raise subprocess.CalledProcessError(128, ["git", "rev-parse", "HEAD"])
        code, path = run(head=broken)
        assert code == 1 and run.made == [] and run.built == [] and not path.exists()
        assert "git could not read the head" in run.said[-1]

    def test_another_base_url_still_aims_at_the_pinned_one(self, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")
        client = live.client_for(KEY)
        assert str(client.base_url).rstrip("/") == live.BASE_URL == "https://api.anthropic.com"
        assert client.max_retries == 0 and client.timeout == live.TIMEOUT == 120.0


class TestTheProjection:
    def test_each_arms_mean_cost_per_measured_call_times_its_calls_in_full(self):
        # A failed call has no usage, and is left out of the mean.
        golden = evaluation_fakes.GOLDEN
        cells = [{"arm": a.name, "calls": [
            {"model": a.model, "input_tokens": 1000, "output_tokens": 100},
            {"model": a.model, "input_tokens": None, "output_tokens": None}]}
            for a in plans.ARMS]
        projected = live.projection(cells, golden)
        full = plans.cells("full", golden)
        for a in plans.ARMS:
            assert projected[a.name] == prices.call_cost(a.model, 1000, 100) * sum(
                c.arm == a.name for c in full)

    def test_an_arm_with_no_measured_call_is_refused(self):
        cells = [{"arm": a.name, "calls": [{"model": a.model, "input_tokens": None,
                                            "output_tokens": None}]} for a in plans.ARMS]
        with pytest.raises(live.Refused):
            live.projection(cells, evaluation_fakes.GOLDEN)


class TestTheCommandLine:
    def test_a_wrong_cap_is_a_usage_error(self, capsys):
        assert cli.main(["run", "--plan", "pilot", "--results", "r.jsonl", "--expect-head",
                         HEAD, "--max-cost-usd", "lots"]) == 2

    def test_a_wrong_plan_is_a_usage_error(self, capsys):
        with pytest.raises(SystemExit) as stopped:
            cli.main(["run", "--plan", "half", "--results", "r.jsonl", "--expect-head", HEAD])
        assert stopped.value.code == 2

    def test_verify(self, tmp_path, capsys):
        path = tmp_path / "r.jsonl"
        path.write_bytes(b"{nope}\n")
        assert cli.main(["verify", str(path)]) == 1
        assert "not_json" in capsys.readouterr().out
        assert cli.main(["verify", str(tmp_path / "none.jsonl")]) == 1
