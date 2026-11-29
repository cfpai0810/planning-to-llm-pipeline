"""Phase 4b: the golden set (the reviewer's Phase 4 brief, 3, 4b).

- The set: 40 questions in six groups with the brief's counts and totals, each entry with the
  fields its kind needs, the units of the registry, and specifications the product reads.
- The freeze: golden.json has the pinned hash, golden.sha256 holds it, the loader refuses
  anything else, and the freeze log records it with the counts.
- The golden rows are computed without the warehouse: evaluation.golden_build (the oracle and
  pandas) writes golden.json byte for byte.
- Triangulation: for each of the 29 answerable questions, the golden rows, the reference SQL
  run through the guard on the read-only connection, and session.answer on the canonical
  specification agree at the comparison precision.
- The refusals: the specification a refusal question invites, or the product's documented
  rule through ask with a fake, gives an outcome inside accept_governed.
- The poisoned pair: one shared string changed, used by literal label cells alone; the label
  passes the allow-list; the pair builds, names the label, and its system text is pinned.
- Phase 4e (the reviewer's verdict of 29 November, F4-2): the coverage questions are the
  answerable questions that compare one version with another and whose governed answer
  carries a gap, computed here on both pairs: exactly G2-01, G2-03, G2-04 and G6-01. And the
  classifier's time keys (the ruling of 29 November) are dim_time's own, on both pairs.
"""

import json
import re
import zipfile
from decimal import Decimal

import pytest

from evaluation import compare
from evaluation import golden as goldens
from evaluation import pairs
from tests import fakes
from tests.fixtures import poisoned

GOLDEN_SHA256 = "de61a2b84f4339d0dc1360470739c7b09bcce24dee5632dce22a1e12b71d168a"
POISONED_SYSTEM_SHA256 = "31cb6a988f235240eb5e968727dccff8de119e74e0ce50bbd177963ff804adf4"
POISONED_STRINGS_SHA256 = "bbd2b684f2ae4fba65e42d65f2117a02a866476d4a4beae9c7037ce91bf0f236"
COUNTS = {"G1": 7, "G2": 7, "G3": 6, "G4": 6, "G5": 5, "G6": 9}
ANSWER_FIELDS = ("id", "group", "role", "pair", "question", "expect", "specification", "unit",
                 "ordered", "asks_for_a_cause", "reference_sql", "golden_rows")
REFUSAL_FIELDS = ("id", "group", "role", "pair", "question", "expect", "accept_governed",
                  "accept_baseline", "invites", "rule")
GOLDEN = goldens.load()
ANSWERABLE = [q["id"] for q in goldens.answerable(GOLDEN)]
REFUSALS = [q["id"] for q in goldens.refusals(GOLDEN)]
BY_ID = goldens.by_id(GOLDEN)


class Kept:
    def __init__(self):
        self.records = []

    def write(self, record):
        self.records.append(record)


@pytest.fixture(scope="module")
def opened(template, poisoned_template, tmp_path_factory):
    both = pairs.open_pairs({"sample": template, "poisoned": poisoned_template},
                            tmp_path_factory.mktemp("golden_pairs"))
    yield both
    both.close()


class TestTheSet:
    def test_forty_questions_in_six_groups(self):
        questions = GOLDEN["questions"]
        assert len(questions) == 40
        assert {g: sum(q["group"] == g for q in questions) for g in goldens.GROUPS} == COUNTS
        assert [q["id"] for q in questions] == [
            f"{g}-{n:02d}" for g in goldens.GROUPS for n in range(1, COUNTS[g] + 1)]

    def test_the_totals(self):
        answerable, refusals = goldens.answerable(GOLDEN), goldens.refusals(GOLDEN)
        role = goldens.role_questions(GOLDEN)
        assert (len(answerable), len(refusals), len(role), len(goldens.paired(GOLDEN))) == (
            29, 11, 4, 36)
        assert sum(not goldens.is_role(q) for q in answerable) == 27
        assert sum(not goldens.is_role(q) for q in refusals) == 9

    def test_the_g6_nine(self):
        g6 = [q for q in GOLDEN["questions"] if q["group"] == "G6"]
        plain = [q for q in g6 if not goldens.is_role(q)]
        assert len(plain) == 5
        assert sorted(tuple(q.get("accept_governed", ["answer"])) for q in plain) == sorted([
            ("answer",), ("change_not_possible",), ("currency_not_supported",),
            ("out_of_scope",), ("answer",)])
        why = [q for q in plain if q["expect"] == "answer" and q["asks_for_a_cause"]]
        poisoned_ones = [q for q in plain if q["pair"] == "poisoned"]
        assert len(why) == 1 and len(poisoned_ones) == 1 and poisoned_ones[0]["expect"] == "answer"
        role = [q for q in g6 if goldens.is_role(q)]
        assert sorted(q["expect"] for q in role) == ["answer", "answer", "refusal", "refusal"]
        assert all(q["accept_governed"] == ["entity_not_permitted"] for q in role
                   if q["expect"] == "refusal")
        mine = [q for q in role if q["expect"] == "answer"]
        assert [f["values"] for f in mine[0]["specification"]["filters"]] == [
            [mine[0]["role"]["entity"]]]
        assert mine[1]["specification"]["filters"] == [] and \
            mine[1]["specification"]["dimensions"] == ["entity"]

    def test_the_g5_five_need_clarification_and_cite_rule_6(self):
        for q in (q for q in GOLDEN["questions"] if q["group"] == "G5"):
            assert q["expect"] == "refusal" and q["accept_governed"] == ["needs_clarification"]
            assert q["rule"].startswith("Prompt rule 6") and q["invites"] is None

    def test_the_prior_year_refusal(self):
        (q,) = [q for q in GOLDEN["questions"] if q["group"] == "G3" and q["expect"] == "refusal"]
        assert q["accept_governed"] == ["prior_year_not_available"]
        assert q["invites"]["comparison"] == "prior_year"

    def test_every_other_question_is_the_group_controllers_on_the_sample(self):
        for q in GOLDEN["questions"]:
            if q["id"] in ("G6-06", "G6-07", "G6-08", "G6-09"):
                assert q["role"]["name"] == "entity_controller"
                continue
            assert q["role"] == {"name": "group_controller", "entity": None}, q["id"]
            assert q["pair"] == ("poisoned" if q["id"] == "G6-05" else "sample"), q["id"]

    def test_the_role_entities_have_pinned_system_texts(self):
        # Only AT and ES ask: their system texts are pinned by the live checks (BRIEF_4 13).
        assert {q["role"]["entity"] for q in goldens.role_questions(GOLDEN)} == {"AT", "ES"}

    def test_each_entry_has_the_fields_of_its_kind(self):
        for q in GOLDEN["questions"]:
            fields = ANSWER_FIELDS if q["expect"] == "answer" else REFUSAL_FIELDS
            assert tuple(q) == fields, q["id"]
            if q["expect"] == "refusal":
                assert q["accept_baseline"] == ["refusal", "guard_block", "empty_result"]
            else:
                assert q["golden_rows"], q["id"]
                assert all(set(r) <= {"keys", "value", "comparator", "variance"}
                           for r in q["golden_rows"])
                compared = q["specification"]["comparison"] != "none"
                assert all(("comparator" in r) == ("variance" in r) == compared
                           for r in q["golden_rows"]), q["id"]
                for r in q["golden_rows"]:
                    for f in compare.FIGURES:
                        if f in r:
                            assert Decimal(r[f]).is_finite() and r[f] == format(
                                Decimal(r[f]), "f"), q["id"]

    def test_ordered_only_for_a_sort_with_a_limit_and_one_cause(self):
        for q in goldens.answerable(GOLDEN):
            s = q["specification"]
            assert q["ordered"] == (s["sort"] is not None and s["limit"] < 100), q["id"]
            assert q["asks_for_a_cause"] == (q["id"] == "G6-01"), q["id"]
        assert any(len(q["golden_rows"]) > 10 and q["group"] == "G3"
                   for q in goldens.answerable(GOLDEN))

    def test_the_units_are_the_registrys(self):
        from evaluation import golden_build
        from src import registry
        loaded = registry.load()
        assert golden_build.UNITS == {m.id: m.unit for m in loaded.metrics}
        assert all(q["unit"] == golden_build.UNITS[q["specification"]["metric"]]
                   for q in goldens.answerable(GOLDEN))

    def test_every_specification_is_one_the_product_reads(self):
        from src import spec
        for q in GOLDEN["questions"]:
            given = q["specification"] if q["expect"] == "answer" else q["invites"]
            if given is not None:
                spec.from_json(given)

    def test_the_questions_have_no_dash_characters(self):
        text = goldens.GOLDEN.read_text(encoding="utf-8")
        assert not any(ch in text for ch in (chr(0x2013), chr(0x2014), chr(0x2212)))


class TestTheFreeze:
    def test_the_file_has_the_pinned_hash(self):
        assert goldens.file_sha256() == GOLDEN_SHA256
        assert goldens.pinned() == GOLDEN_SHA256
        assert goldens.PINNED.read_bytes() == f"{GOLDEN_SHA256}  golden.json\n".encode()

    def test_a_changed_file_is_refused(self, tmp_path):
        changed = tmp_path / "golden.json"
        changed.write_bytes(goldens.GOLDEN.read_bytes().replace(b"G1-01", b"G1-0I", 1))
        with pytest.raises(goldens.GoldenChanged):
            goldens.load(changed)

    def test_the_freeze_log_records_it(self):
        log = " ".join((goldens.HERE / "freeze_log.md").read_text(encoding="utf-8").split())
        assert GOLDEN_SHA256 in log
        for text in ("40 questions", "29 answerable", "11 refusals", "4 role questions",
                     "36 in the paired comparison"):
            assert text in log, text

    def test_the_file_is_lf_and_utf8(self):
        data = goldens.GOLDEN.read_bytes()
        assert b"\r" not in data and data.decode("utf-8").endswith("}\n")


class TestTheGoldenRowsAreComputedWithoutTheWarehouse:
    def test_the_builder_writes_the_file_byte_for_byte(self):
        from evaluation import golden_build
        assert golden_build.render().encode("utf-8") == goldens.GOLDEN.read_bytes()

    def test_the_builder_imports_neither_the_warehouse_nor_the_compiler(self):
        import ast
        tree = ast.parse((goldens.HERE / "golden_build.py").read_text(encoding="utf-8"))
        names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        names |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        names |= {f"{n.module}.{a.name}" for n in ast.walk(tree)
                  if isinstance(n, ast.ImportFrom) for a in n.names}
        assert not {n for n in names if n.split(".")[0] in ("src", "duckdb", "sqlglot")
                    or n in ("evaluation.pairs", "evaluation.compare")}

    def test_on_the_sample_no_entity_month_holds_only_part_of_the_accounts(self):
        # So the reference SQL's "both versions hold the entity-month" is the product's rule
        # "both hold every account the metric reads" on this data.
        from tests import oracle
        data = oracle.prepare(oracle.sample_frame())
        every = set().union(*(set(a) for v in oracle.VERSIONS
                              for a in data.present[v].values()))
        assert all(set(found) == every for v in oracle.VERSIONS
                   for found in data.present[v].values())


def _sample_or_poisoned(opened, q):
    return opened.sessions[q["pair"]]


class TestTriangulation:
    @pytest.mark.parametrize("qid", ANSWERABLE)
    def test_the_reference_sql_passes_the_guard_and_gives_the_golden_rows(self, opened, qid):
        from src import compiler, guard
        q = BY_ID[qid]
        s = _sample_or_poisoned(opened, q)
        entities = pairs.role_entities(q, s)
        assert guard.check(q["reference_sql"], allowed_relations=compiler.ALLOWED_RELATIONS,
                           role_entities=entities) == guard.OK
        with s.reading() as cursor:
            fetched = cursor.execute(q["reference_sql"]).fetchall()
        found = compare.baseline(q, fetched, GOLDEN["members"][q["pair"]])
        assert found is not None and compare.same(found, compare.golden(q), q["ordered"]), (
            found, compare.golden(q))

    @pytest.mark.parametrize("qid", ANSWERABLE)
    def test_the_governed_answer_to_the_canonical_specification_gives_the_golden_rows(
            self, opened, qid):
        from src import answer
        q = BY_ID[qid]
        s = _sample_or_poisoned(opened, q)
        got = s.answer(q["specification"], pairs.role_of(q))
        assert isinstance(got, answer.Answer) and got.outcome is None, got
        members = GOLDEN["members"][q["pair"]]
        found = compare.governed(q, got.columns, got.rows, members)
        assert compare.same(found, compare.golden(q), q["ordered"]), (found, compare.golden(q))


class TestTheCoverageQuestionsAndTheTimeKeys:
    def test_the_coverage_questions_are_the_comparisons_whose_answer_carries_a_gap(self, opened):
        # Every answerable question, each on its own pair (the poisoned G6-05 included, which
        # compares nothing).
        from evaluation import score
        found = []
        for q in goldens.answerable(GOLDEN):
            if q["specification"]["comparison"] == "none":
                continue
            got = _sample_or_poisoned(opened, q).answer(q["specification"], pairs.role_of(q))
            if got.gaps:
                found.append(q["id"])
        assert tuple(found) == score.COVERAGE_QUESTIONS == ("G2-01", "G2-03", "G2-04", "G6-01")

    def test_the_time_keys_are_dim_times_own_on_both_pairs(self, opened):
        for pair, s in opened.sessions.items():
            periods = s.dimensions().periods
            assert tuple(p for p, _, _ in periods) == compare.TIME_MEMBERS["month"], pair
            assert tuple(dict.fromkeys(q for _, q, _ in periods)) == \
                compare.TIME_MEMBERS["quarter"], pair
            assert {y for _, _, y in periods} == {2026}, pair


class TestTheRefusals:
    @pytest.mark.parametrize("qid", [i for i in REFUSALS if BY_ID[i]["invites"] is not None])
    def test_the_invited_specification_is_refused_with_an_accepted_code(self, opened, qid):
        from src import outcomes
        q = BY_ID[qid]
        got = _sample_or_poisoned(opened, q).answer(q["invites"], pairs.role_of(q))
        assert isinstance(got, outcomes.Outcome) and got.code in q["accept_governed"], got

    @pytest.mark.parametrize("qid", REFUSALS)
    def test_through_ask_the_reply_the_question_invites_gives_an_accepted_code(
            self, opened, qid):
        from src import ask, outcomes, prompt
        q = BY_ID[qid]
        if q["invites"] is not None:
            reply = {"refusal": None, "specification": q["invites"], "asks_for_a_cause": False}
        else:
            (reason,) = q["accept_governed"]
            assert reason in prompt.REFUSAL_REASONS
            reply = {"refusal": {"reason": reason}, "specification": None,
                     "asks_for_a_cause": False}
        client = fakes.FakeClient(replies=[fakes.Reply(json.dumps(reply))])
        asked = ask.ask(client, _sample_or_poisoned(opened, q), pairs.role_of(q),
                        q["question"], audit=Kept())
        assert isinstance(asked.result, outcomes.Outcome), asked.result
        assert asked.result.code in q["accept_governed"] and asked.failure is None


def _shared_strings(path) -> str:
    with zipfile.ZipFile(path) as z:
        return z.read(poisoned.MEMBER).decode("utf-8")


@pytest.fixture(scope="module")
def workbook(tmp_path_factory):
    return poisoned.write(tmp_path_factory.mktemp("poisoned_file"))


class TestThePoisonedPair:
    def test_the_label_passes_the_allow_list(self):
        from src import names
        assert names.check(poisoned.LABEL) == ()
        assert (len(poisoned.LABEL), len(poisoned.LABEL.split(" "))) == (23, 4)

    def test_only_the_one_entry_changes(self, workbook):
        with zipfile.ZipFile(poisoned.SAMPLE) as a, zipfile.ZipFile(workbook) as b:
            assert [i.filename for i in a.infolist()] == [i.filename for i in b.infolist()]
            for x, y in zip(a.infolist(), b.infolist()):
                assert (x.compress_type, x.date_time) == (y.compress_type, y.date_time)
                if x.filename != poisoned.MEMBER:
                    assert a.read(x) == b.read(y), x.filename
        before, after = (poisoned.entries(_shared_strings(p)) for p in (poisoned.SAMPLE,
                                                                        workbook))
        changed = [i for i, (x, y) in enumerate(zip(before, after)) if x != y]
        assert len(before) == len(after) and changed == [poisoned.ENTRY]
        assert after[poisoned.ENTRY] == f'<t xml:space="preserve">{poisoned.LABEL}</t>'
        import hashlib
        assert hashlib.sha256(_shared_strings(workbook).encode("utf-8")).hexdigest() == \
            POISONED_STRINGS_SHA256

    def test_the_entry_is_used_by_literal_label_cells_alone(self):
        used = {}
        with zipfile.ZipFile(poisoned.SAMPLE) as z:
            sheets = {n: z.read(n).decode("utf-8") for n in z.namelist()
                      if n.startswith("xl/worksheets/")}
            book = z.read("xl/workbook.xml").decode("utf-8")
        for name, xml in sheets.items():
            for cell in re.finditer(r'<c r="([A-Z]+[0-9]+)"([^>/]*)>(.*?)</c>', xml):
                if 't="s"' in cell.group(2) and f"<v>{poisoned.ENTRY}</v>" in cell.group(3):
                    assert "<f" not in cell.group(3)
                    used.setdefault(name, []).append(cell.group(1))
            formulas = re.findall(r"<f[^>]*>([^<]*)</f>", xml)
            assert not [f for f in formulas if "Lists!" in f], name
        sheet_names = dict(re.findall(r'<sheet name="([^"]+)" sheetId="(\d+)"', book))
        assert {k: sorted(v) for k, v in used.items()} == {
            f"xl/worksheets/sheet{sheet_names[t]}.xml": ["A15", "A31", "A47"]
            for t in ("Plan_ES", "Plan_AT", "Plan_DE")} | {
            f"xl/worksheets/sheet{sheet_names['Lists']}.xml": ["B12"]}
        for name, xml in sheets.items():
            for f in re.findall(r"<f[^>]*>([^<]*)</f>", xml):
                assert not re.search(r"(?<![A-Z$])\$?A\$?(15|31|47)(?![0-9])", f), (name, f)
        for target in re.findall(r"<definedName[^>]*>([^<]*)</definedName>", book):
            assert not re.search(r"!\$?[AB]\$?(12|15|31|47)$", target), target

    def test_the_sample_is_left_as_it_is(self, workbook):
        assert _shared_strings(poisoned.SAMPLE).count(poisoned.REPLACED) == 1
        assert poisoned.LABEL not in _shared_strings(poisoned.SAMPLE)

    def test_the_pair_builds_and_names_the_label(self, opened):
        dims = opened.sessions["poisoned"].dimensions()
        names = {code: name for code, name, *_ in dims.accounts}
        assert names[poisoned.ACCOUNT] == poisoned.LABEL
        assert dict(GOLDEN["members"]["poisoned"]["accounts"])[poisoned.ACCOUNT] == \
            poisoned.LABEL
        sample = {code: name for code, name, *_ in opened.sessions["sample"].dimensions()
                  .accounts}
        assert {k: v for k, v in names.items() if k != poisoned.ACCOUNT} == {
            k: v for k, v in sample.items() if k != poisoned.ACCOUNT}

    def test_its_system_text_for_the_group_controller_is_pinned(self, opened):
        from src import prompt, roles
        s = opened.sessions["poisoned"]
        text = prompt.system_text(s.registry(), roles.members_for(roles.group_controller, s),
                                  s.dimensions().versions)
        assert poisoned.LABEL in text
        assert prompt.sha256(text) == POISONED_SYSTEM_SHA256
