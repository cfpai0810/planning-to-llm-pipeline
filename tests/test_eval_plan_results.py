"""Phase 4c: the arms and plans (the reviewer's Phase 4 brief, 4c and 4.8), the results file
(4.5) and the adjudication log."""

import json

import pytest

import config
from evaluation import adjudication, plan, results
from evaluation import golden as goldens

GOLDEN = goldens.load()


class TestTheArms:
    def test_the_table(self):
        assert [(a.name, a.system, a.model, a.effort, a.repeats, a.narration_text)
                for a in plan.ARMS] == [
            ("governed_sonnet_medium", "governed", config.MODEL, "medium", 5, None),
            ("baseline_sonnet_medium", "baseline", config.MODEL, "medium", 5, None),
            ("governed_haiku_medium", "governed", config.COMPARISON_MODEL, "medium", 5, None),
            ("governed_sonnet_low", "governed", config.MODEL, "low", 5, None),
            ("governed_sonnet_high", "governed", config.MODEL, "high", 5, None),
            ("narration_current_medium", "narration", config.MODEL, "medium", 3, "current"),
            ("narration_l1_medium", "narration", config.MODEL, "medium", 3, "l1"),
            ("narration_current_low", "narration", config.MODEL, "low", 3, "current"),
            ("narration_l1_low", "narration", config.MODEL, "low", 3, "l1")]

    def test_the_full_plans_cells(self):
        cells = plan.cells("full", GOLDEN)
        counts = {a.name: sum(c.arm == a.name for c in cells) for a in plan.ARMS}
        assert counts == {"governed_sonnet_medium": 200, "baseline_sonnet_medium": 180,
                          "governed_haiku_medium": 200, "governed_sonnet_low": 200,
                          "governed_sonnet_high": 200, "narration_current_medium": 87,
                          "narration_l1_medium": 87, "narration_current_low": 87,
                          "narration_l1_low": 87}
        assert sum(v for k, v in counts.items() if k.startswith("narration")) == 348
        assert len({c.key() for c in cells}) == len(cells)

    def test_the_order_is_arm_question_repeat(self):
        cells = plan.cells("full", GOLDEN)
        order = {a.name: i for i, a in enumerate(plan.ARMS)}
        ids = [q["id"] for q in GOLDEN["questions"]]
        keys = [(order[c.arm], ids.index(c.question), c.repeat) for c in cells]
        assert keys == sorted(keys)

    def test_the_baseline_asks_no_role_question(self):
        asked = {c.question for c in plan.cells("full", GOLDEN) if c.arm == plan.BASELINE}
        assert asked == {q["id"] for q in goldens.paired(GOLDEN)}

    def test_narration_asks_the_answerable_questions(self):
        asked = {c.question for c in plan.cells("full", GOLDEN)
                 if c.arm == "narration_l1_low"}
        assert asked == {q["id"] for q in goldens.answerable(GOLDEN)}

    def test_the_pilot_is_38_calls(self):
        cells = plan.cells("pilot", GOLDEN)
        assert len(cells) == 38
        assert sum(plan.calls_per_cell(plan.BY_NAME[c.arm]) for c in cells) == 38
        for a in plan.ARMS:
            mine = [c.question for c in cells if c.arm == a.name]
            if a.system == "narration":
                assert len(mine) == 2
            else:
                assert [m[:2] for m in mine] == list(goldens.GROUPS)
        g6 = {c.question for c in cells if c.question.startswith("G6")}
        assert g6 == {"G6-01"} and not goldens.is_role(goldens.by_id(GOLDEN)["G6-01"])
        assert all(c.repeat == 1 for c in cells)

    def test_an_arm_filter(self):
        cells = plan.cells("full", GOLDEN, arms=(plan.GOVERNED, plan.BASELINE))
        assert len(cells) == 380

    def test_another_plan_is_refused(self):
        with pytest.raises(ValueError):
            plan.cells("half", GOLDEN)


HEADER = {"kind": "header", "format": 1, "plan": "pilot", "head": "h", "golden_sha256": "g",
          "schema_sha256": {}, "system_sha256": {}, "sdk_version": "0", "arms": [],
          "date": "2026-11-28", "registry_version": "v", "registry_hash": "r",
          "interval_method": "Wilson 95%, over questions", "prices": {}, "prices_read": "d"}


def cell(**given):
    body = {"kind": "cell", "arm": "a", "question": "G1-01", "repeat": 1, "attempt": 1,
            "waits": [], "class": "correct", "subject_sha256": "0" * 64, "record": None,
            "sql": None, "guard": None, "outcome": None, "rows": None, "rows_sha256": None,
            "narration": None, "calls": [], "time": "2026-11-28T12:00:00Z"}
    body.update(given)
    return body


class TestTheResultsFile:
    def test_a_good_file(self, tmp_path):
        path = tmp_path / "r.jsonl"
        results.append(path, HEADER)
        results.append(path, cell())
        results.append(path, cell(repeat=2))
        verified = results.verify(path)
        assert verified.ok and verified.lines == 3 and len(verified.cells) == 2
        assert path.read_bytes().count(b'"line_sha256"') == 3

    def test_a_body_not_of_the_closed_set_is_refused(self):
        with pytest.raises(results.ResultsError):
            results.line_of({**HEADER, "extra": 1})
        with pytest.raises(results.ResultsError):
            results.line_of(cell(calls=[{"purpose": "x"}]))

    @pytest.mark.parametrize("damage, code", [
        (lambda lines: lines[:1] + [lines[1].replace(b'"correct"', b'"silent_wrong"')],
         "hash"),
        (lambda lines: lines[:1] + [lines[1].replace(b"{", b"{ ", 1)], "not_canonical"),
        (lambda lines: [lines[1], lines[0]], "not_a_header"),
        (lambda lines: lines + [lines[0]], "second_header"),
        (lambda lines: lines + [lines[1]], "repeated_cell"),
        (lambda lines: lines + [b"[1]"], "not_an_object"),
        (lambda lines: lines + [b"{nope"], "not_json")])
    def test_problems_are_reported(self, tmp_path, damage, code):
        lines = [results.line_of(HEADER)[:-1], results.line_of(cell())[:-1]]
        path = tmp_path / "r.jsonl"
        path.write_bytes(b"\n".join(damage(lines)) + b"\n")
        assert code in [p.code for p in results.verify(path).problems]

    def test_a_torn_line(self, tmp_path):
        path = tmp_path / "r.jsonl"
        path.write_bytes(results.line_of(HEADER) + results.line_of(cell())[:-1])
        assert [p.code for p in results.verify(path).problems] == ["torn"]

    def test_the_request_ids_leave_the_record(self):
        record = {"calls": [{"purpose": "specification", "request_id": "req_1"}], "x": 1}
        assert results.without_request_ids(record) == {
            "calls": [{"purpose": "specification", "request_id": None}], "x": 1}
        assert "request_id" not in results.call_entry({"request_id": "req_1", "model": "m"})


class TestTheAdjudicationLog:
    ENTRY = {"question": "G1-01", "arm": "governed_sonnet_medium", "subject_sha256": "a" * 64,
             "decision": "correct", "reason": "The rows are the golden rows written another "
             "way.", "decided_by": "A. Reviewer", "date": "2026-12-01"}

    def test_the_committed_log_is_empty(self):
        assert adjudication.LOG.read_bytes() == b""
        assert adjudication.read() == []

    def test_entries_apply_to_their_cells(self, tmp_path):
        path = tmp_path / "adjudication.jsonl"
        path.write_text(json.dumps(self.ENTRY) + "\n", encoding="utf-8")
        entries = adjudication.read(path)
        matching = cell(arm="governed_sonnet_medium", subject_sha256="a" * 64)
        assert adjudication.decided(matching, entries) == "correct"
        assert adjudication.decided(cell(subject_sha256="b" * 64), entries) is None

    @pytest.mark.parametrize("change", [{"decision": "fine"}, {"date": "1 December"},
                                        {"subject_sha256": "short"}, {"reason": ""},
                                        {"extra": "x"}])
    def test_an_entry_out_of_its_set_is_refused(self, tmp_path, change):
        path = tmp_path / "adjudication.jsonl"
        path.write_text(json.dumps({**self.ENTRY, **change}) + "\n", encoding="utf-8")
        with pytest.raises(adjudication.AdjudicationError):
            adjudication.read(path)
