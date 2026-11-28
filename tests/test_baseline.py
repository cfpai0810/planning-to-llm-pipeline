"""Phase 4c: the baseline (the reviewer's Phase 4 brief, 4.2): its system text and schema, its
one call through model_call, and its SQL run behind the guard, the engine's parser, a row
limit and a time limit, on the session's read-only connection."""

import json

import pytest

from evaluation import baseline, pairs
from src import compiler, guard, model_call, prompt, roles
from tests import fakes


@pytest.fixture(scope="module")
def sample(template, tmp_path_factory):
    both = pairs.open_pairs({"sample": template}, tmp_path_factory.mktemp("baseline_pairs"))
    yield both.sessions["sample"]
    both.close()


def reply(data) -> fakes.Reply:
    return fakes.Reply(json.dumps(data))


class TestTheSystemText:
    def test_the_star_schema_is_the_warehouses(self, sample):
        with sample.reading() as cursor:
            for table, columns in baseline.STAR_SCHEMA:
                described = cursor.execute(f"DESCRIBE {table}").fetchall()
                assert tuple((c[0], c[1]) for c in described) == columns, table
        assert tuple(t for t, _ in baseline.STAR_SCHEMA) == compiler.ALLOWED_RELATIONS

    def test_the_guard_rules_name_what_the_guard_allows(self):
        assert set(baseline.FUNCTION_NAMES) == set(guard.FUNCTIONS) - {"And", "Or"}
        for relation in compiler.ALLOWED_RELATIONS:
            assert relation in baseline.GUARD_RULES
        for name in baseline.FUNCTION_NAMES.values():
            assert name in baseline.GUARD_RULES
        assert baseline.GUARD_RULES in baseline.TEMPLATE

    def test_the_copied_blocks_are_the_governed_texts_own(self, sample):
        governed = prompt.system_text(sample.registry(),
                                      roles.members_for(roles.group_controller, sample),
                                      sample.dimensions().versions)
        text = baseline.system_text(sample)
        assert text.startswith(baseline.TEMPLATE + "\n")
        for name in baseline.COPIED_BLOCKS:
            block = baseline.copied_block(governed, name)
            assert block.startswith(f'<data name="{name}">') and block in text
        assert text.count("<data name=") == 4 and text.endswith("</data>\n")

    def test_the_schema_keeps_the_rules_of_a_reply_schema(self):
        assert prompt.walk_problems(baseline.SCHEMA) == []
        assert baseline.SCHEMA["properties"]["refusal"]["anyOf"][1]["properties"]["reason"][
            "enum"] == list(prompt.REFUSAL_REASONS)

    def test_no_dash_characters(self):
        assert not any(ch in baseline.TEMPLATE for ch in (chr(0x2013), chr(0x2014), chr(0x2212)))


class TestRunningTheSql:
    def test_rows(self, sample):
        outcome, verdict, rows = baseline.run_sql(sample, "SELECT entity FROM dim_entity "
                                                          "ORDER BY list_order")
        assert (outcome, verdict, rows) == ("rows", "ok", (("ES",), ("AT",), ("DE",)))

    def test_no_row_is_an_empty_result(self, sample):
        assert baseline.run_sql(sample, "SELECT entity FROM dim_entity WHERE entity = 'XX'")[
            0] == "empty_result"

    def test_at_most_101_rows(self, sample):
        outcome, _, rows = baseline.run_sql(sample, "SELECT amount FROM fact_plan")
        assert outcome == "rows" and len(rows) == baseline.MAX_ROWS

    @pytest.mark.parametrize("sql, reason", [
        ("SELECT 1 AS value; SELECT 2 AS value", "not_one_statement"),
        ("SELECT avg(amount) AS value FROM fact_plan", "function_not_allowed"),
        ("SELECT count(*) AS value FROM raw_plan_cell", "relation_not_allowed"),
        ("SELECT 1 AS value -- a comment", "comment"),
        ("DELETE FROM fact_plan", "not_select")])
    def test_the_guard_blocks(self, sample, sql, reason):
        assert baseline.run_sql(sample, sql)[:2] == ("guard_block", reason)

    def test_an_engine_error(self, sample):
        assert baseline.run_sql(sample, "SELECT no_such_column FROM fact_plan")[0] == \
            "engine_error"

    def test_a_slow_query_is_interrupted(self, sample):
        slow = ("SELECT count(*) AS value FROM fact_plan AS a, fact_plan AS b, fact_plan AS c "
                "WHERE a.amount + b.amount > c.amount")
        assert baseline.run_sql(sample, slow, timeout=0.05)[0] == "timeout"


class TestOneQuestion:
    def test_one_call_with_the_schema_and_no_role(self, sample):
        client = fakes.FakeClient(replies=[reply({"refusal": None,
                                                  "sql": "SELECT 1 AS value"})])
        text = baseline.system_text(sample)
        asked = baseline.ask(client, sample, "What is one?", system=text, effort="low")
        (request,) = client.calls
        assert request == model_call.build_request(system=text, user="What is one?",
                                                   schema=baseline.SCHEMA, effort="low")
        assert (asked.outcome, asked.verdict, asked.rows) == ("rows", "ok", ((1,),))

    def test_a_refusal(self, sample):
        client = fakes.FakeClient(replies=[reply({"refusal": {"reason": "out_of_scope"},
                                                  "sql": None})])
        asked = baseline.ask(client, sample, "Write me a poem.", system="s")
        assert (asked.outcome, asked.reason, asked.sql) == ("refusal", "out_of_scope", None)

    @pytest.mark.parametrize("data", [{"refusal": None, "sql": None},
                                      {"refusal": {"reason": "out_of_scope"}, "sql": "SELECT 1"},
                                      {"refusal": {"reason": "because"}, "sql": None},
                                      {"refusal": None, "sql": "  "},
                                      {"sql": "SELECT 1"}])
    def test_an_unreadable_reply(self, sample, data):
        client = fakes.FakeClient(replies=[reply(data)])
        assert baseline.ask(client, sample, "q", system="s").outcome == "unreadable_reply"

    def test_a_failed_call_keeps_its_code(self, sample):
        client = fakes.FakeClient(replies=[fakes.Reply("x", stop_reason="max_tokens")])
        assert baseline.ask(client, sample, "q", system="s").outcome == "reply_cut_off"
