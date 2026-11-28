"""Phase 4d: the report (the reviewer's Phase 4 brief, 4.9): docs/evaluation.md is the report
generated with no results yet, byte for byte; the report is fixed text filled from the
results file, the golden file and the adjudication log, the same bytes from the same inputs;
and its sections are the brief's."""

import re
from pathlib import Path

from evaluation import __main__ as cli
from evaluation import golden as goldens
from evaluation import report, results, stats

ROOT = Path(__file__).resolve().parent.parent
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

    def test_no_count_is_typed_in_its_fixed_text(self):
        # Review pass 2: the counts come from the golden file, and the fixed sentences hold
        # no number of their own.
        smaller = {**GOLDEN, "questions": [q for q in GOLDEN["questions"]
                                           if q["group"] != "G6"]}
        text = report.render(smaller, "0" * 64, [])
        assert "31 questions in 5 groups" in text and "G6 adversarial and access 0" in text
        words = r"\b(one|two|three|four|five|six|seven|eight|nine|ten)\b"
        for line in report.LIMITS + (report.NOT_RUN, report.READ_FIRST):
            assert not re.search(r"\d", line) and not re.search(words, line, re.I), line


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
