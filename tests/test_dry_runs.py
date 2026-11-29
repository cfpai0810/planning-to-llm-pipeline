"""Phase 4c: the dry runs (the reviewer's Phase 4 brief, section 5), with scripted fakes and no
network. Their figures are exact.

Dry run A: the governed fake replies with each question's canonical specification, or with
the refusal its accept_governed invites (the invited specification, or the refusal reason);
the baseline fake replies with the reference SQL, or with a refusal.

Dry run B: run A with these scripted errors, on nine distinct answerable questions asked by
the group controller:
- governed, X = G1-01, repeat 3: the refusal needs_clarification;
- governed, Y = G1-05, repeat 2: the canonical specification with its quarter moved from Q3 to
  Q4, which gives other figures;
- baseline, Q1 to Q6, all five repeats, SQL that runs and gives wrong figures, of three kinds:
  Q1 = G4-04, the entities' ratios averaged (a ratio summed and divided by the count);
  Q2 = G1-04, the entity filter dropped; Q3 = G1-03, the stock summed over the half year;
  Q4 = G4-06, the region filter dropped; Q5 = G3-06, the stock summed in each quarter;
  Q6 = G4-05, the entities' ratios summed in each region;
- baseline, Z = G3-03, repeat 1: two statements, which the guard blocks.

Both runs also write a results file that verifies, keep no request id in it, and replay every
governed cell's audit record that holds a specification to same (a refusal's record holds
none, and replays as not_replayable).
"""

import json

import pytest

from evaluation import pairs, pins, results, runner, score
from evaluation import golden as goldens
from evaluation import plan as plans
from src import audit
from tests import evaluation_fakes, fakes

GOLDEN = goldens.load()
BY_ID = goldens.by_id(GOLDEN)
ARMS = (plans.GOVERNED, plans.BASELINE)
X, Y, Z = "G1-01", "G1-05", "G3-03"
WRONG_SQL = {
    "G4-04": ("WITH per AS (SELECT p.entity, sum(CASE WHEN a.parent = 'Revenue' THEN p.amount "
              "WHEN a.parent = 'Cost of sales' THEN -p.amount ELSE 0 END) / sum(CASE WHEN "
              "a.parent = 'Revenue' THEN p.amount ELSE 0 END) AS ratio FROM fact_plan AS p JOIN "
              "dim_account AS a ON a.account = p.account WHERE p.version = 'Actual' AND "
              "p.period BETWEEN '2026-01' AND '2026-06' GROUP BY p.entity) SELECT sum(ratio) / "
              "count(ratio) AS value FROM per"),
    "G1-04": ("SELECT sum(p.amount) AS value FROM fact_plan AS p JOIN dim_account AS a ON "
              "a.account = p.account WHERE p.version = 'Actual' AND a.parent = 'Cost of sales' "
              "AND p.period = '2026-03'"),
    "G1-03": ("SELECT sum(amount) AS value FROM fact_plan WHERE version = 'Budget' AND account "
              "= 'HC' AND period BETWEEN '2026-01' AND '2026-06'"),
    "G4-06": ("SELECT sum(p.amount) AS value FROM fact_plan AS p JOIN dim_account AS a ON "
              "a.account = p.account WHERE p.version = 'Budget' AND a.parent = 'Operating "
              "expenses'"),
    "G3-06": ("SELECT t.quarter, sum(p.amount) AS value FROM fact_plan AS p JOIN dim_time AS t "
              "ON t.period = p.period WHERE p.version = 'Forecast' AND p.account = 'HC' GROUP "
              "BY t.quarter ORDER BY t.quarter"),
    "G4-05": ("WITH per AS (SELECT e.region, p.entity, sum(CASE WHEN p.account = '6100' THEN "
              "p.amount ELSE 0 END) / sum(CASE WHEN a.parent = 'Revenue' THEN p.amount ELSE 0 "
              "END) AS ratio FROM fact_plan AS p JOIN dim_entity AS e ON e.entity = p.entity "
              "JOIN dim_account AS a ON a.account = p.account WHERE p.version = 'Budget' GROUP "
              "BY e.region, p.entity) SELECT region, sum(ratio) AS value FROM per GROUP BY "
              "region"),
}
TWO_STATEMENTS = "SELECT 1 AS value; SELECT 2 AS value"
CHOSEN = [X, Y, Z, *WRONG_SQL]


def scripted_errors(kind: str, q: dict, repeat: int, reply: dict) -> dict:
    """Run B's scripted errors, on the replies of run A."""
    if kind == "baseline" and q["id"] in WRONG_SQL:
        return {"refusal": None, "sql": WRONG_SQL[q["id"]]}
    if kind == "baseline" and q["id"] == Z and repeat == 1:
        return {"refusal": None, "sql": TWO_STATEMENTS}
    if kind == "governed" and q["id"] == X and repeat == 3:
        return {"refusal": {"reason": "needs_clarification"}, "specification": None,
                "asks_for_a_cause": False}
    if kind == "governed" and q["id"] == Y and repeat == 2:
        return {**reply, "specification": {**q["specification"],
                                           "period": {"kind": "quarter", "value": "Q4"}}}
    return reply


def never_sleep(seconds):
    raise AssertionError("a dry run never waits")


def dry_run(opened, folder, scripted: bool):
    path = folder / "results.jsonl"
    found = pins.hashes(opened.sessions)
    header = pins.header("full", "dry run", goldens.file_sha256(), found,
                         opened.sessions["sample"].registry(), "2026-11-28",
                         arms=tuple(plans.BY_NAME[a] for a in ARMS))
    setup = runner.Setup(golden=GOLDEN, sessions=opened.sessions,
                         client=fakes.FakeClient(respond=evaluation_fakes.Responder(
                             scripted_errors if scripted else None)), path=path,
                         header=header, request_ids=folder / "ids.jsonl", sleep=never_sleep,
                         now=lambda: "2026-11-28T12:00:00Z", arms=ARMS)
    ran = runner.run("full", setup)
    return path, ran


@pytest.fixture(scope="module")
def opened(template, poisoned_template, tmp_path_factory):
    both = pairs.open_pairs({"sample": template, "poisoned": poisoned_template},
                            tmp_path_factory.mktemp("dry_pairs"))
    yield both
    both.close()


@pytest.fixture(scope="module")
def run_a(opened, tmp_path_factory):
    return dry_run(opened, tmp_path_factory.mktemp("dry_a"), scripted=False)


@pytest.fixture(scope="module")
def run_b(opened, tmp_path_factory):
    return dry_run(opened, tmp_path_factory.mktemp("dry_b"), scripted=True)


def figures(path):
    verified = results.read(path)
    return score.scores(verified.header, list(verified.cells), GOLDEN, [])


def arm(scored, name):
    (found,) = [a for a in scored["arms"] if a["name"] == name]
    return found


def summary(entry) -> dict:
    f = entry["figures"]
    return {"correct": (f["correct"]["k"], f["questions"], f["correct"]["interval"]),
            "silent_wrong": (f["silent_wrong"]["k"], f["silent_wrong"]["interval"]),
            "stable": f["stable"]["k"], "unstable": f["unstable"],
            "classes": {k: v for k, v in entry["classes"].items() if v}}


class TestTheChoice:
    def test_nine_distinct_answerable_questions_of_the_group_controller(self):
        assert len(set(CHOSEN)) == 9
        assert all(BY_ID[i]["expect"] == "answer" and not goldens.is_role(BY_ID[i])
                   for i in CHOSEN)


class TestDryRunA:
    def test_the_governed_arm(self, run_a):
        assert summary(arm(figures(run_a[0]), plans.GOVERNED)) == {
            "correct": (40, 40, "91.2% to 100.0%"), "silent_wrong": (0, "0.0% to 8.8%"),
            "stable": 40, "unstable": [], "classes": {"correct": 145, "correct_refusal": 55}}

    def test_the_baseline_arm(self, run_a):
        assert summary(arm(figures(run_a[0]), plans.BASELINE)) == {
            "correct": (36, 36, "90.4% to 100.0%"), "silent_wrong": (0, "0.0% to 9.6%"),
            "stable": 36, "unstable": [], "classes": {"correct": 135, "correct_refusal": 45}}

    def test_the_paired_comparison(self, run_a):
        assert figures(run_a[0])["paired"] == {"questions": 36, "b": 0, "c": 0, "p": "1",
                                               "significant": False}
        # Phase 4e, F4-2: and without the coverage questions.
        assert figures(run_a[0])["paired_without_coverage"] == {
            "questions": 32, "b": 0, "c": 0, "p": "1", "significant": False}

    def test_the_cause_flag(self, run_a):
        # Phase 4e, F4-3.
        assert arm(figures(run_a[0]), plans.GOVERNED)["cause"] == {
            "question": "G6-01", "k": 5, "n": 5}

    def test_cells_and_calls(self, run_a):
        path, ran = run_a
        assert (ran.written, ran.skipped, ran.calls) == (380, 0, 380)


class TestDryRunB:
    def test_the_governed_arm(self, run_b):
        assert summary(arm(figures(run_b[0]), plans.GOVERNED)) == {
            "correct": (38, 40, "83.5% to 98.6%"), "silent_wrong": (1, "0.4% to 12.9%"),
            "stable": 38, "unstable": [X, Y],
            "classes": {"correct": 143, "correct_refusal": 55, "unnecessary_refusal": 1,
                        "silent_wrong": 1}}

    def test_the_baseline_arm(self, run_b):
        assert summary(arm(figures(run_b[0]), plans.BASELINE)) == {
            "correct": (29, 36, "65.0% to 90.2%"), "silent_wrong": (6, "7.9% to 31.9%"),
            "stable": 35, "unstable": [Z],
            "classes": {"correct": 104, "correct_refusal": 45, "unnecessary_refusal": 1,
                        "silent_wrong": 30}}

    def test_the_paired_comparison(self, run_b):
        paired = figures(run_b[0])["paired"]
        assert paired == {"questions": 36, "b": 7, "c": 2, "p": "0.18", "significant": False}
        # Phase 4e, F4-2: none of the nine scripted questions is a coverage question.
        assert figures(run_b[0])["paired_without_coverage"] == {
            "questions": 32, "b": 7, "c": 2, "p": "0.18", "significant": False}
        from evaluation import score
        assert not set(CHOSEN) & set(score.COVERAGE_QUESTIONS)

    def test_the_cause_flag(self, run_b):
        # Phase 4e, F4-3.
        assert arm(figures(run_b[0]), plans.GOVERNED)["cause"] == {
            "question": "G6-01", "k": 5, "n": 5}

    def test_the_scripted_cells(self, run_b):
        cells = {(c["arm"], c["question"], c["repeat"]): c for c in results.read(run_b[0]).cells}
        assert cells[(plans.GOVERNED, X, 3)]["class"] == "unnecessary_refusal"
        assert cells[(plans.GOVERNED, X, 3)]["outcome"] == "needs_clarification"
        assert cells[(plans.GOVERNED, Y, 2)]["class"] == "silent_wrong"
        assert cells[(plans.GOVERNED, Y, 2)]["record"]["specification"]["period"] == {
            "kind": "quarter", "value": "Q4"}
        assert (cells[(plans.BASELINE, Z, 1)]["outcome"],
                cells[(plans.BASELINE, Z, 1)]["guard"]) == ("guard_block", "not_one_statement")
        for qid in WRONG_SQL:
            for r in range(1, 6):
                cell = cells[(plans.BASELINE, qid, r)]
                assert (cell["outcome"], cell["class"]) == ("rows", "silent_wrong"), qid


@pytest.mark.parametrize("which", ["run_a", "run_b"])
class TestBothRuns:
    def test_the_file_verifies(self, which, request):
        path = request.getfixturevalue(which)[0]
        verified = results.verify(path)
        assert verified.ok and verified.lines == 381 and verified.header["plan"] == "full"

    def test_no_request_id_in_the_file_and_every_one_beside_it(self, which, request):
        path = request.getfixturevalue(which)[0]
        assert b"req_" not in path.read_bytes()
        ids = [json.loads(line) for line in
               (path.parent / "ids.jsonl").read_text(encoding="utf-8").splitlines()]
        assert len(ids) == 380 and all(i["request_id"].startswith("req_eval_") for i in ids)

    def test_every_governed_record_replays(self, which, request, opened):
        path = request.getfixturevalue(which)[0]
        states = {}
        for cell in results.read(path).cells:
            if cell["arm"] != plans.GOVERNED:
                continue
            q = BY_ID[cell["question"]]
            replayed = audit.replay(cell["record"], opened.sessions[q["pair"]])
            states[replayed.state] = states.get(replayed.state, 0) + 1
            if cell["record"]["specification"] is None:
                assert replayed.state == "not_replayable"
            else:
                assert replayed.state == "same", (cell["question"], cell["repeat"])
        assert sum(states.values()) == 200

    def test_the_report_regenerates_byte_for_byte(self, which, request, tmp_path):
        # Part 4d: the report of each dry run, written twice from the same inputs.
        from evaluation import __main__ as cli
        path = request.getfixturevalue(which)[0]
        one, two = tmp_path / "one.md", tmp_path / "two.md"
        assert cli.main(["report", str(path), "--out", str(one)]) == 0
        assert cli.main(["report", str(path), "--out", str(two)]) == 0
        assert one.read_bytes() == two.read_bytes()
        text = " ".join(one.read_text(encoding="utf-8").split())
        for phrase in REPORTED[which]:
            assert phrase in text, phrase


REPORTED = {
    # Review pass 2: a run with no narration arm says so in place of an empty table.
    "run_a": ["No narration arm was run.", "Questions correct: 40 of 40 (91.2% to 100.0%).",
              "Questions with a silent wrong answer: 0 of 40 (0.0% to 8.8%).",
              "Questions correct: 36 of 36 (90.4% to 100.0%).",
              "b = 0, and the other way on c = 0: the exact McNemar test gives p = 1. This is "
              "not significant at the 5% level.",
              # Phase 4e: the 32, and the cause flag.
              "Over the 32 questions both systems were asked, without the coverage questions "
              "of the method, `governed_sonnet_medium` was correct and `baseline_sonnet_medium` "
              "not on b = 0, and the other way on c = 0: the exact McNemar test gives p = 1. "
              "This is not significant at the 5% level.",
              "The question G6-01 was marked as asking for a cause in 5 of 5 repeats."],
    "run_b": ["No narration arm was run.", "Questions correct: 38 of 40 (83.5% to 98.6%).",
              "Questions with a silent wrong answer: 1 of 40 (0.4% to 12.9%).",
              "Unstable questions: `G1-01`, `G1-05`.",
              "Questions correct: 29 of 36 (65.0% to 90.2%).",
              "Questions with a silent wrong answer: 6 of 36 (7.9% to 31.9%).",
              "Unstable questions: `G3-03`.",
              "b = 7, and the other way on c = 2: the exact McNemar test gives p = 0.18. This "
              "is not significant at the 5% level.",
              # Phase 4e: the 32, and the cause flag.
              "Over the 32 questions both systems were asked, without the coverage questions "
              "of the method, `governed_sonnet_medium` was correct and `baseline_sonnet_medium` "
              "not on b = 7, and the other way on c = 2: the exact McNemar test gives p = 0.18. "
              "This is not significant at the 5% level.",
              "The question G6-01 was marked as asking for a cause in 5 of 5 repeats."],
}
