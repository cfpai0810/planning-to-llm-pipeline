"""One language: docs/glossary.md and the variants it retires (brief 6.5).

docs/glossary.md lists the agreed terms, each with the variants it retires.
This test reads the text a reader meets (the README and docs, the command
line, the code's comments, docstrings and strings, the SQL files, and the
comments and docstrings of the tests) and fails if a retired variant comes
back. It follows the P6 glossary test: a string that is a single identifier
(a dictionary key, a column name) is not prose and is not read.

Part 2e adds the governed layer's terms, seeded by the Phase 2 brief, and
retires two variants: KPI for metric, and scenario for version. A retired
variant may be kept in a named place, with its reason: the export contract's
table of generic terms maps an export's "scenario" to the version, and the
pages' theme kit, carried from P6 and left as it is while the pages stay
stubs, names a widget the "KPI tile".

Part 3e adds the question path's terms (question, refusal reason, narration, flag, run id,
audit record and replay), each with the variants it retires, as proposals for the reviewer.

Part 4d adds the evaluation's terms (golden set, golden answer, arm, silent wrong answer,
baseline, adjudication and stable question), each with the variants it retires, as proposals
for the reviewer, and reads the evaluation package and the poisoned fixture's builder too.
"""

import io
import re
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GLOSSARY = ROOT / "docs" / "glossary.md"

# The agreed terms, as docs/glossary.md writes them. Part 2e adds the governed layer's terms
# (proposals for the reviewer, seeded by the Phase 2 brief, section 7).
TERMS = ("batch", "batch record", "break", "control", "check", "reconcile", "acknowledge",
         "acknowledgement", "pair", "promote", "promotion", "plan", "Actual", "Budget",
         "Forecast", "version", "entity", "account", "line item", "period", "ledger",
         "ledger sign", "presentation sign", "star schema",
         "metric", "registry", "specification", "validate", "compile", "guard", "role",
         "session", "template", "held", "coverage", "gap", "matched months", "closing value",
         "ratio of sums", "outcome", "provenance",
         # Part 3e: the question path's terms, approved on 28 November 2026.
         "question", "refusal reason", "narration", "flag", "run id", "audit record", "replay",
         # Part 4d: the evaluation's terms, proposals for the reviewer.
         "golden set", "golden answer", "arm", "silent wrong answer", "baseline",
         "adjudication", "stable question")

# The retired variants: (the term to say instead, the variants as the glossary lists them, a
# pattern that finds them in prose, and the places not read for them).
PAGES = ("streamlit_app/", "scripts/shoot.py", "tests/test_theme.py")
RETIRED = (
    ("batch", ("dataset", "data set", "data load"),
     r"(?i)\bdata ?sets?\b|\bdata loads?\b", ()),
    ("break", ("discrepancy", "mismatch", "reconciling item", "exception item"),
     r"(?i)\bdiscrepanc(y|ies)\b|\bmismatch(es)?\b|\breconciling items?\b|\bexception items?\b",
     ()),
    ("acknowledge", ("sign off", "sign-off", "approve a break"),
     r"(?i)\bsign(ed|s)?[ -]?off\b|\bsignoffs?\b|\bapprov(e|es|ed|ing) (a|the|each|every) break",
     ()),
    ("promote", ("go live", "make live", "publish a batch", "release a batch"),
     r"(?i)\b(go|goes|went|make|made) live\b|\b(publish|release)(es|ed|ing|s)? (a|the) batch",
     ()),
    ("plan", ("plan file", "planning file"), r"(?i)\bplan(ning)? files?\b", ()),
    ("version", ("scenario",), r"\bscenarios?\b", ("docs/export_contract.md", "streamlit_app/")),
    ("ledger", ("ERP actuals", "ERP extract", "ERP file", "general ledger", "trial balance"),
     r"\bERP (actuals|extract|file)s?\b|(?i:\bgeneral ledger\b|\btrial balances?\b)", ()),
    ("Budget", ("AOP", "annual operating plan"), r"\bAOP\b|(?i:\bannual operating plan\b)", ()),
    ("Forecast", ("outlook", "latest estimate"), r"(?i)\boutlooks?\b|\blatest estimates?\b", ()),
    ("entity", ("business unit", "subsidiary", "legal entity", "company code"),
     r"(?i)\bbusiness units?\b|\bsubsidiar(y|ies)\b|\blegal entit(y|ies)\b|\bcompany codes?\b",
     ()),
    ("account", ("GL account", "GL code", "nominal code", "nominal account"),
     r"\bGL (accounts?|codes?)\b|(?i:\bnominal (codes?|accounts?)\b)", ()),
    ("period", ("time period", "fiscal period", "posting period"),
     r"(?i)\b(time|fiscal|posting) periods?\b", ()),
    ("presentation sign", ("reporting sign", "display sign", "natural sign"),
     r"(?i)\b(reporting|display|natural) signs?\b", ()),
    ("star schema", ("data mart",), r"(?i)\bdata marts?\b", ()),
    ("metric", ("KPI", "key performance indicator"),
     r"\bKPIs?\b|(?i:\bkey performance indicators?\b)", PAGES),
    # Part 3e.
    ("question", ("user query", "free-text query"),
     r"(?i)\buser quer(y|ies)\b|\bfree-text quer(y|ies)\b", ()),
    ("refusal reason", ("decline reason", "rejection reason"),
     r"(?i)\b(decline|rejection) reasons?\b", ()),
    ("narration", ("commentary", "narrative"), r"(?i)\bcommentar(y|ies)\b|\bnarratives?\b", ()),
    ("flag", ("violation", "red flag"), r"(?i)\bviolations?\b|\bred flags?\b", ()),
    ("run id", ("trace id", "correlation id"), r"(?i)\b(trace|correlation) ids?\b", ()),
    ("audit record", ("audit entry", "audit row"), r"(?i)\baudit (entry|entries|rows?)\b", ()),
    ("replay", ("re-execution", "playback"),
     r"(?i)\bre-?execut(e|es|ed|ing|ion|ions)\b|\bplaybacks?\b", ()),
    # Part 4d.
    ("golden set", ("eval set", "benchmark suite"),
     r"(?i)\beval sets?\b|\bbenchmark suites?\b", ()),
    ("golden answer", ("ground truth", "gold label"), r"(?i)\bground truths?\b|\bgold labels?\b",
     ()),
    ("arm", ("treatment", "test condition"), r"(?i)\btreatments?\b|\btest conditions?\b", ()),
    ("silent wrong answer", ("hallucination", "silent error"),
     r"(?i)\bhallucinat(e|es|ed|ing|ion|ions)\b|\bsilent errors?\b", ()),
    ("baseline", ("control group", "naive system"),
     r"(?i)\bcontrol groups?\b|\bnaive systems?\b", ()),
    ("adjudication", ("hand grading", "score override"),
     r"(?i)\bhand grad(e|es|ed|ing)\b|\bscore overrides?\b", ()),
    ("stable question", ("consistent question", "deterministic question"),
     r"(?i)\b(consistent|deterministic) questions?\b", ()),
)


def _reader_text(path: Path, *, docs_only: bool = False) -> list:
    """(line, text) a reader sees: all of a Markdown or SQL file; in Python, the comments,
    docstrings and strings, but not a string that is a single identifier. docs_only keeps
    the comments and docstrings alone, for a test file, whose other strings are test data."""
    text = path.read_text(encoding="utf-8")
    if path.suffix in (".md", ".sql"):
        return list(enumerate(text.splitlines(), start=1))
    kinds = {tokenize.COMMENT, tokenize.STRING, getattr(tokenize, "FSTRING_MIDDLE", -1)}
    pieces = []
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        if tok.type not in kinds or re.fullmatch(r"[rbfRBF]*['\"]*[\w.{}:-]*['\"]*", tok.string):
            continue
        if docs_only and not (tok.type == tokenize.COMMENT or tok.string.startswith('"""')):
            continue
        pieces += [(tok.start[0] + i, line) for i, line in enumerate(tok.string.splitlines())]
    return pieces


def _reader_files() -> list:
    # Part 4d adds the evaluation package: its code and its freeze log.
    patterns = ("README.md", "docs/*.md", "main.py", "config.py", "src/*.py",
                "streamlit_app/*.py", "streamlit_app/*/*.py", "scripts/*.py", "sql/*.sql",
                "evaluation/*.py", "evaluation/*.md", "tests/fixtures/*.py")
    files = [p for pattern in patterns for p in sorted(ROOT.glob(pattern))]
    return [p for p in files if p != GLOSSARY]      # the glossary lists them on purpose


def _kept(relative: str, places: tuple) -> bool:
    return any(relative == p or (p.endswith("/") and relative.startswith(p)) for p in places)


def _retired(text: str, relative: str = "") -> list:
    return [f"{', '.join(variants)} (say {term}): {m.group(0)!r}"
            for term, variants, pattern, kept in RETIRED if not _kept(relative, kept)
            for m in re.finditer(pattern, text)]


def _rows() -> dict:
    """The glossary's table rows: {term: the text of its Retired column}."""
    text = GLOSSARY.read_text(encoding="utf-8")
    return {m[1]: m[2] for m in re.finditer(r"^\| \*\*(.+?)\*\* \|.*\|(.*)\|$", text,
                                            flags=re.MULTILINE)}


# The reviewer's wording of 5 November (verdict, section 3.2) for the four
# entries 1e changed or added.
REVIEWERS_WORDING = {
    "promote": "To record, under a named person, that a pair is the current one; the facts are "
               "rebuilt from it. Refused while any of its breaks has no acknowledgement.",
    "promotion": "the pair, the person who promoted it and the time, and the person and time of "
                 "its last acknowledgement if it had any",
    "check": "`main.py check` does: lands a workbook and a ledger in a temporary warehouse, runs "
             "the five controls and reconcile, prints each batch record and every break, and "
             "promotes nothing.",
    "control": "One of the five examinations of a workbook",
}


def _meanings() -> dict:
    """The glossary's table rows: {term: the text of its Meaning column}."""
    text = GLOSSARY.read_text(encoding="utf-8")
    return {m[1]: m[2].strip() for m in re.finditer(r"^\| \*\*(.+?)\*\* \|(.*?)\|.*\|$", text,
                                                    flags=re.MULTILINE)}


class TestGlossary:
    def test_the_glossary_names_every_agreed_term(self):
        rows = _rows()
        # Changed on purpose in 3e: seven terms of the question path, 41 then.
        # Changed on purpose in 4d: seven terms of the evaluation, 48 then.
        assert tuple(rows) == TERMS and len(TERMS) == 55
        for seed in ("batch", "break", "acknowledge", "promote", "plan", "Actual", "Budget",
                     "Forecast", "entity", "account", "period", "ledger"):
            assert seed in rows, seed

    def test_the_governed_layers_seed_terms_are_named(self):
        # The Phase 2 brief's seeds (section 7), with held and outcome beside them.
        rows = _rows()
        for seed in ("metric", "registry", "specification", "validate", "compile", "guard",
                     "role", "session", "template", "coverage", "gap", "matched months",
                     "closing value", "ratio of sums", "provenance"):
            assert seed in rows, seed

    def test_each_term_lists_the_variants_it_retires(self):
        rows = _rows()
        for term, variants, _, _ in RETIRED:
            listed = [v.strip() for v in rows[term].split(",") if v.strip()]
            assert listed == list(variants), term
        assert {t for t, row in rows.items() if row.strip()} == {t for t, _, _, _ in RETIRED}

    def test_no_retired_variant_in_text_a_reader_sees(self):
        found = [f"{path.relative_to(ROOT).as_posix()}:{line}: {hit}"
                 for path in _reader_files() for line, text in _reader_text(path)
                 for hit in _retired(text, path.relative_to(ROOT).as_posix())]
        found += [f"{path.relative_to(ROOT).as_posix()}:{line}: {hit}"
                  for path in sorted(ROOT.glob("tests/*.py")) if path.name != Path(__file__).name
                  for line, text in _reader_text(path, docs_only=True)
                  for hit in _retired(text, path.relative_to(ROOT).as_posix())]
        assert found == []

    def test_the_places_that_keep_a_retired_variant_are_named_and_still_hold_it(self):
        # Each kept place must still need its exception, or the exception goes.
        kept = {p for _, _, _, places in RETIRED for p in places}
        assert kept == {"docs/export_contract.md", "streamlit_app/", "scripts/shoot.py",
                        "tests/test_theme.py"}
        assert "| scenario | `version` |" in (ROOT / "docs" / "export_contract.md").read_text(
            encoding="utf-8")
        assert "KPI tile" in (ROOT / "streamlit_app" / "lib" / "theme.py").read_text(
            encoding="utf-8")

    def test_each_pattern_fires_on_its_variant_and_not_on_the_term(self):
        for text in ("a new dataset", "the ERP extract", "a GL account", "the AOP",
                     "the latest estimate", "a business unit", "the fiscal period",
                     "the reporting sign", "a discrepancy", "she signed off the break",
                     "the batch goes live", "publish the batch", "the plan file", "a data mart",
                     "a trial balance", "the scenario", "a KPI", "key performance indicators",
                     "a user query", "a free-text query", "a rejection reason", "the commentary",
                     "a narrative", "a violation", "a red flag", "a trace id",
                     "an audit entry", "an audit row", "re-execution", "a playback",
                     "the eval set", "a benchmark suite", "the ground truth", "a gold label",
                     "a treatment", "the test conditions", "a hallucination", "a silent error",
                     "the control group", "a naive system", "hand grading",
                     "a score override", "a consistent question", "deterministic questions"):
            assert _retired(text), text
        for text in ("a batch", "the ledger extract", "an account", "the Budget",
                     "the Forecast", "an entity", "the period", "the presentation sign",
                     "a break", "she acknowledged the break", "the pair is promoted",
                     "the planning workbook", "the star schema", "the published figures",
                     "the ledger sign", "file metadata", "a release of the app", "the version",
                     "a metric", "a block labelled Scenario", "the question", "a refusal reason",
                     "the narration", "a flag", "the run id", "the audit record",
                     "the audit line", "a replay", "the query", "the request id",
                     "the golden set", "a golden answer", "an arm", "a silent wrong answer",
                     "the baseline", "an adjudication", "a stable question", "the control",
                     "a test of the set"):
            assert not _retired(text), text

    def test_the_four_entries_the_reviewer_worded(self):
        meanings = _meanings()
        for term, wording in REVIEWERS_WORDING.items():
            assert wording in meanings[term], term
        assert meanings["check"].startswith("What `main.py check` does:")
        assert "check" not in meanings["control"]
        assert _rows()["check"].strip() == ""

    def test_the_guard_entry_as_the_reviewer_worded_it_on_11_november(self):
        # D4 approved the seventeen terms with one edit, after F23: the guard is a second line
        # behind the compiler's fixed templates, not behind the read-only connection.
        meaning = _meanings()["guard"]
        assert meaning == ("The check every compiled query passes before it runs: one SELECT "
                           "of the allowed tables, with the role's filter in place. A second "
                           "line behind the compiler's fixed templates.")
        assert "read-only connection" not in meaning
        notes = " ".join(GLOSSARY.read_text(encoding="utf-8").split("\n## Notes\n", 1)[1].split())
        assert ("The governed layer's terms (metric to provenance) were added in part 2e and "
                "approved by the reviewer on 11 November (D4), with the guard's entry "
                "reworded.") in notes
