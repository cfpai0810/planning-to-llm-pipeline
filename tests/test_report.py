"""Phase 4d: the report (the reviewer's Phase 4 brief, 4.9): docs/evaluation.md is the report
generated with no results yet, byte for byte; the report is fixed text filled from the
results file, the golden file and the adjudication log, the same bytes from the same inputs;
and its sections are the brief's.

Phase 4e (the reviewer's verdict of 29 November): the method names the coverage questions
(F4-2) and the paired comparison is also given without them; each governed arm says in how
many repeats the "why" question was marked as asking for a cause (F4-3); and the limits say
the ratio question is narrow on this sample (F4-4)."""

import re
from pathlib import Path

from evaluation import __main__ as cli
from evaluation import golden as goldens
from evaluation import report, results, score, stats

ROOT = Path(__file__).resolve().parent.parent
GOV_ARM, BASE_ARM = "`governed_sonnet_medium`", "`baseline_sonnet_medium`"
DOC = ROOT / "docs" / "evaluation.md"
GOLDEN = goldens.load()
HEADER = {"kind": "header", "format": 1, "plan": "full", "head": "0" * 40,
          "golden_sha256": goldens.file_sha256(), "schema_sha256": {}, "system_sha256": {},
          "sdk_version": "0.0", "date": "2026-12-01", "registry_version": "v1",
          "registry_hash": "1" * 64, "interval_method": stats.METHOD, "prices": {},
          "prices_read": "2026-10-20",
          "arms": [{"name": "governed_sonnet_medium", "system": "governed", "model": "m",
                    "effort": "medium", "repeats": 1, "narration_text": None},
                   {"name": "baseline_sonnet_medium", "system": "baseline", "model": "m",
                    "effort": "medium", "repeats": 1, "narration_text": None},
                   {"name": "narration_l1_low", "system": "narration", "model": "m",
                    "effort": "low", "repeats": 1, "narration_text": "l1"}]}


def cell(arm, question, klass, **given):
    body = {"kind": "cell", "arm": arm, "question": question, "repeat": 1, "attempt": 1,
            "waits": [], "class": klass, "subject_sha256": "a" * 64, "record": None,
            "sql": None, "guard": None, "outcome": None, "rows": None, "rows_sha256": None,
            "narration": None, "calls": [], "time": "2026-12-01T10:00:00Z"}
    body.update(given)
    return body


class TestTheCommittedPage:
    def test_it_is_the_report_with_no_results_byte_for_byte(self):
        assert DOC.read_bytes() == report.render(GOLDEN, goldens.file_sha256(), []).encode(
            "utf-8")

    def test_the_command_writes_it(self, tmp_path, capsys):
        out = tmp_path / "evaluation.md"
        assert cli.main(["report", "--out", str(out)]) == 0
        assert out.read_bytes() == DOC.read_bytes()

    def test_it_holds_the_method_and_the_fixed_lines(self):
        text = DOC.read_text(encoding="utf-8")
        assert report.NOT_RUN in text and report.READ_FIRST in text
        # Review pass 2: with no results file, the page says where its arms come from.
        assert report.GENERATED_BEFORE in text and report.GENERATED not in text
        assert "40 questions in 6 groups" in text and goldens.file_sha256() in text
        assert "Wilson 95%, over questions" in text
        for limit in report.LIMITS:
            assert limit in text
        assert "## Findings" not in text and "\r" not in text
        # Phase 4e: the coverage sentence with the questions' ids, and the ratio limit; and no
        # paired figures, since there are no results.
        assert report.COVERAGE in text and report.RATIO_LIMIT in report.LIMITS
        assert "`G2-01`, `G2-03`, `G2-04` and `G6-01`" in text
        assert "b = " not in text and "marked as asking for a cause" not in text

    def test_no_count_is_typed_in_its_fixed_text(self):
        # Review pass 2: the counts come from the golden file, and the fixed sentences hold
        # no number of their own. Changed on purpose in 4e: a question's id (G4-04, in the
        # ratio limit) is a name, not a number, and is read past.
        smaller = {**GOLDEN, "questions": [q for q in GOLDEN["questions"]
                                           if q["group"] != "G6"]}
        text = report.render(smaller, "0" * 64, [])
        assert "31 questions in 5 groups" in text and "G6 adversarial and access 0" in text
        words = r"\b(one|two|three|four|five|six|seven|eight|nine|ten)\b"
        for line in report.LIMITS + (report.NOT_RUN, report.READ_FIRST):
            line = re.sub(r"\bG\d-\d\d\b", "", line)
            assert not re.search(r"\d", line) and not re.search(words, line, re.I), line

    def test_the_coverage_sentence_and_the_ratio_limit_are_the_reviewers(self):
        assert report.COVERAGE == (
            "Four questions compare Actual with Budget over months where an entity holds no "
            "Actual: the governed path compares only the months both versions hold, and the "
            "baseline's text does not state that rule, so the paired comparison is also shown "
            "without them.")
        assert len(score.COVERAGE_QUESTIONS) == 4          # the sentence's "Four"
        assert report.RATIO_LIMIT == (
            "On this sample the entities' gross margins are close, so averaging them instead "
            "of taking the ratio of sums moves the group's figure only in the last place kept: "
            "G4-04 catches that error, but narrowly.")


class TestARenderedReport:
    def _path(self, tmp_path):
        path = tmp_path / "r.jsonl"
        results.append(path, HEADER)
        paired = [q["id"] for q in goldens.paired(GOLDEN)]
        for i, q in enumerate(paired):
            results.append(path, cell("governed_sonnet_medium", q, "correct"))
            results.append(path, cell("baseline_sonnet_medium", q,
                                      "silent_wrong" if i < 2 else "correct"))
        results.append(path, cell("narration_l1_low", "G1-01", "shown", narration={
            "mode_shown": "model", "state": "shown", "flags_by_kind": {}, "unnamed_flags": 0,
            "text_shown": "t", "model_text": None, "failure": None}))
        return path

    def test_the_same_inputs_give_the_same_bytes(self, tmp_path):
        path = self._path(tmp_path)
        one, two = tmp_path / "a.md", tmp_path / "b.md"
        assert cli.main(["report", str(path), "--out", str(one)]) == 0
        assert cli.main(["report", str(path), "--out", str(two)]) == 0
        assert one.read_bytes() == two.read_bytes()

    def test_its_sections_and_figures(self, tmp_path):
        verified = results.read(self._path(tmp_path))
        text = report.render(GOLDEN, goldens.file_sha256(), [], verified.header,
                             list(verified.cells))
        assert report.GENERATED in text and report.GENERATED_BEFORE not in text
        assert report.NO_NARRATION not in text and "| `narration_l1_low` | 1 | 0 |" in text
        for heading in ("## Method", "## Each arm", "## The paired comparison",
                        "## The role questions", "## Haiku, and the effort sweep",
                        "## Narration", "## Cost", "## Adjudications", "## Limits"):
            assert heading in text, heading
        assert "Questions correct: 36 of 36 (90.4% to 100.0%)." in text
        assert "Questions correct: 34 of 36" in text
        assert "b = 2, and the other way on c = 0" in text
        assert f"p = 0.5. This is {stats.NOT_SIGNIFICANT}." in text
        assert report.NOT_RUN not in text and text.endswith(report.READ_FIRST + "\n")

    def test_the_unclassified_cells_are_listed_until_decided(self, tmp_path):
        # Review pass 2: 4.1's unclassified cells are listed for the reviewer.
        path = tmp_path / "u.jsonl"
        results.append(path, HEADER)
        results.append(path, cell("governed_sonnet_medium", "G5-01", "unclassified",
                                  subject_sha256="b" * 64))
        verified = results.read(path)
        text = report.render(GOLDEN, goldens.file_sha256(), [], verified.header,
                             list(verified.cells))
        assert "## Cells for adjudication" in text
        assert f"| `governed_sonnet_medium` | `G5-01` | 1 | `{'b' * 64}` |" in text
        entry = {"question": "G5-01", "arm": "governed_sonnet_medium",
                 "subject_sha256": "b" * 64, "decision": "correct_refusal",
                 "reason": "Another reason, read by hand.", "decided_by": "A. Reviewer",
                 "date": "2026-12-02"}
        text = report.render(GOLDEN, goldens.file_sha256(), [entry], verified.header,
                             list(verified.cells))
        assert "No cell is left unclassified." in text

    def test_every_adjudication_is_listed(self, tmp_path):
        verified = results.read(self._path(tmp_path))
        entry = {"question": "G1-01", "arm": "baseline_sonnet_medium",
                 "subject_sha256": "a" * 64, "decision": "correct",
                 "reason": "Read again by hand.", "decided_by": "A. Reviewer",
                 "date": "2026-12-02"}
        text = report.render(GOLDEN, goldens.file_sha256(), [entry], verified.header,
                             list(verified.cells))
        assert "| `G1-01` | `baseline_sonnet_medium` |" in text and "Read again by hand." in text
        assert "Questions correct: 35 of 36" in text      # the decision applied to its cell


class TestThePhase4eLines:
    """The paired comparison over the 36 and without the coverage questions, and the cause
    flag of each governed arm."""

    def _path(self, tmp_path):
        path = tmp_path / "e.jsonl"
        header = {**HEADER, "arms": HEADER["arms"][:2] + [
            {"name": "governed_sonnet_low", "system": "governed", "model": "m",
             "effort": "low", "repeats": 3, "narration_text": None}]}
        results.append(path, header)
        for q in (q["id"] for q in goldens.paired(GOLDEN)):
            wrong = q in ("G1-01", "G1-02", "G2-01")       # G2-01 is a coverage question
            results.append(path, cell("baseline_sonnet_medium", q,
                                      "silent_wrong" if wrong else "correct"))
            if q != "G6-01":
                results.append(path, cell("governed_sonnet_medium", q, "correct"))
        for repeat, flag in ((1, True), (2, False), (3, None)):
            record = None if flag is None else {"asks_for_a_cause": flag}
            results.append(path, cell("governed_sonnet_medium", "G6-01", "correct",
                                      repeat=repeat, record=record))
        return path

    def _text(self, tmp_path):
        verified = results.read(self._path(tmp_path))
        return report.render(GOLDEN, goldens.file_sha256(), [], verified.header,
                             list(verified.cells))

    def test_the_paired_comparison_over_the_36_and_the_32(self, tmp_path):
        text = self._text(tmp_path)
        assert (f"Over the 36 questions both systems were asked, {GOV_ARM} was correct and "
                f"{BASE_ARM} not on b = 3, and the other way on c = 0: the exact McNemar test "
                f"gives p = 0.25. This is {stats.NOT_SIGNIFICANT}.") in text
        assert (f"Over the 32 questions both systems were asked, without the coverage "
                f"questions of the method, {GOV_ARM} was correct and {BASE_ARM} not on b = 2, "
                f"and the other way on c = 0: the exact McNemar test gives p = 0.5. This is "
                f"{stats.NOT_SIGNIFICANT}.") in text

    def test_the_cause_flag_of_each_governed_arm(self, tmp_path):
        text = self._text(tmp_path)
        # A repeat with no record, or no flag, counts in n and not in k.
        assert text.count("marked as asking for a cause") == 1
        assert "- The question G6-01 was marked as asking for a cause in 1 of 3 repeats." in text

    def test_the_scores(self, tmp_path):
        verified = results.read(self._path(tmp_path))
        scored = score.scores(verified.header, list(verified.cells), GOLDEN, [])
        assert scored["paired"] == {"questions": 36, "b": 3, "c": 0, "p": "0.25",
                                    "significant": False}
        assert scored["paired_without_coverage"] == {"questions": 32, "b": 2, "c": 0,
                                                     "p": "0.5", "significant": False}
        causes = {a["name"]: a.get("cause") for a in scored["arms"]}
        assert causes == {"governed_sonnet_medium": {"question": "G6-01", "k": 1, "n": 3},
                          "baseline_sonnet_medium": None, "governed_sonnet_low": None}


class TestTheCommandRefuses:
    # Review pass 2: each a line and exit 1, never a traceback, and nothing written.
    def test_a_results_file_that_is_not_there(self, tmp_path, capsys):
        out = tmp_path / "e.md"
        assert cli.main(["report", str(tmp_path / "none.jsonl"), "--out", str(out)]) == 1
        assert "there is no such file" in capsys.readouterr().out and not out.exists()

    def test_a_results_file_of_another_golden_file(self, tmp_path, capsys):
        path, out = tmp_path / "r.jsonl", tmp_path / "e.md"
        results.append(path, {**HEADER, "golden_sha256": "f" * 64})
        assert cli.main(["report", str(path), "--out", str(out)]) == 1
        assert "another golden file" in capsys.readouterr().out and not out.exists()

    def test_an_adjudication_log_out_of_its_set(self, tmp_path, capsys, monkeypatch):
        from evaluation import adjudication
        log, out = tmp_path / "adjudication.jsonl", tmp_path / "e.md"
        log.write_text('{"question": "G1-01"}\n', encoding="utf-8")
        monkeypatch.setattr(adjudication, "LOG", log)
        monkeypatch.setattr(adjudication.read, "__defaults__", (log,))
        assert cli.main(["report", "--out", str(out)]) == 1
        assert "nothing was written" in capsys.readouterr().out and not out.exists()
