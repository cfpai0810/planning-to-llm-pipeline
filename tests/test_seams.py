"""Phase 4a: the carry-overs from Phase 3, and the seams the evaluation harness needs (the
reviewer's Phase 4 brief, section 3, 4a).

- The glossary's note says the question path's terms were approved on 28 November 2026, and
  narration's withheld notice has its new wording.
- model_call.call_model, ask.ask and narration.narrate may name a call's model and effort: the
  model config.MODEL or config.COMPARISON_MODEL, the effort low, medium or high; None is
  config.py's. Anything else raises ValueError before anything is sent. narrate also takes the
  narration call's system text. ask passes its model and effort to the specification call
  alone, and never names the narration call's.
- With no new keyword every request is what 5415172 sent: the pins of the schema, the system
  texts and the narration system text hold.
- The recording fake takes either model and the three efforts, and still refuses anything
  else.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

import config
from tests import fakes

ROOT = Path(__file__).resolve().parent.parent
NOON = datetime(2026, 11, 8, 12, 0, 0, tzinfo=timezone.utc)
SCHEMA_SHA256 = "4eeb3f6a918e3f55d6c5123a53a81e70b1937e897406de3a2be0bba0fcb15a19"
SYSTEM_SHA256 = {
    "group view": "c28b29477d8af007424d3228f89aeb549644ec24a7c620ebf5c2469bd5f3a5be",
    "entity view: AT": "363a393db4751de1bb3d5a1e3599b0b3ce5e2384a58755f5bf01f902035ae8b7",
    "entity view: ES": "39e2f01d04d4cfded91a56229882f6597a264adaebc41af85315adefe0321d7e"}
NARRATION_SYSTEM_SHA256 = "a2c824f5f2d8731c1dd583e7460c7851fa25b57dd6fe680a116e310d37de235e"
BY_ENTITY = {"metric": "revenue", "version": "Actual", "dimensions": ["entity"], "filters": [],
             "period": {"kind": "ytd", "value": "2026-06"}, "comparison": "budget",
             "sort": None, "limit": 100}
WORDS = "Actual revenue for Calder Foods Austria was 3,983,040 EUR."


def reply(specification=BY_ENTITY) -> str:
    return json.dumps({"refusal": None, "specification": specification,
                       "asks_for_a_cause": False})


class Kept:
    def __init__(self):
        self.records = []

    def write(self, record):
        self.records.append(record)


@pytest.fixture(scope="module")
def sample(template, tmp_path_factory):
    from src import session
    pool = session.Sessions(template, root=tmp_path_factory.mktemp("seams"))
    s = pool.open()
    s.acknowledge_many("sample", [(b.break_id, "A. Reviewer", "accepted")
                                  for b in s.breaks("sample")], clock=lambda: NOON)
    s.promote("sample", "P. Promoter", clock=lambda: NOON)
    yield s
    pool.close_all()


class TestTheCarryOvers:
    def test_the_glossary_note_says_the_terms_were_approved(self):
        text = " ".join((ROOT / "docs" / "glossary.md").read_text(encoding="utf-8").split())
        assert ("The question path's terms (question to replay) were added in part 3e, and "
                "approved by the reviewer on 28 November 2026.") in text
        assert "to approve at the final review" not in text

    def test_the_withheld_notice_and_its_quotation(self):
        from src import narration
        assert narration.NOTICE_WITHHELD == ("The model's wording was not shown because it did "
                                             "not pass the checks against the computed figures.")
        ask_doc = " ".join((ROOT / "docs" / "ask.md").read_text(encoding="utf-8").split())
        assert f'"{narration.NOTICE_WITHHELD}"' in ask_doc
        assert "did not match the computed figures" not in ask_doc


class TestModelAndEffortForACall:
    def test_the_efforts_are_low_medium_and_high(self):
        from src import model_call
        assert model_call.EFFORTS == ("low", "medium", "high")

    def test_a_call_carries_the_model_and_effort_it_names(self):
        from src import model_call
        client = fakes.FakeClient(replies=[fakes.Reply("Ready.")])
        result = model_call.call_model(client, system="s", user="u",
                                       model=config.COMPARISON_MODEL, effort="low")
        (request,) = client.calls
        assert (request["model"], request["output_config"]["effort"]) == (
            config.COMPARISON_MODEL, "low")
        assert (result.audit_record()["model"], result.audit_record()["effort"]) == (
            config.COMPARISON_MODEL, "low")

    def test_none_is_config_and_the_default_request_is_unchanged(self):
        from src import model_call
        assert model_call.chosen() == (config.MODEL, config.EFFORT)
        assert model_call.chosen(config.COMPARISON_MODEL) == (config.COMPARISON_MODEL,
                                                              config.COMPARISON_EFFORT)
        client = fakes.FakeClient(replies=[fakes.Reply("Ready.")])
        model_call.call_model(client, system="s", user="u")
        assert client.calls == [model_call.build_request(system="s", user="u",
                                                         model=config.MODEL,
                                                         effort=config.EFFORT)]

    @pytest.mark.parametrize("model, effort", [("another-model", None), (None, "xhigh"),
                                               (None, "max"), (config.MODEL, "Medium"),
                                               (config.COMPARISON_MODEL, "")])
    def test_an_unknown_model_or_effort_raises_before_anything_is_sent(self, model, effort):
        from src import model_call
        client = fakes.FakeClient(replies=[fakes.Reply("Ready.")])
        with pytest.raises(ValueError):
            model_call.call_model(client, system="s", user="u", model=model or config.MODEL,
                                  effort=effort)
        with pytest.raises(ValueError):
            model_call.chosen(model, effort)
        assert client.calls == []


class TestAskPassesItsModelAndEffortToTheSpecificationCall:
    def test_the_specification_call_alone(self, sample):
        from src import ask, roles
        client = fakes.FakeClient(replies=[fakes.Reply(reply()), fakes.Reply(WORDS)])
        seam = Kept()
        asked = ask.ask(client, sample, roles.group_controller, "Revenue by entity?",
                        audit=seam, narrate="model", model=config.COMPARISON_MODEL,
                        effort="high")
        assert asked.failure is None and len(client.calls) == 2
        specification, narrated = client.calls
        assert (specification["model"], specification["output_config"]["effort"]) == (
            config.COMPARISON_MODEL, "high")
        assert (narrated["model"], narrated["output_config"]["effort"]) == (config.MODEL,
                                                                            config.EFFORT)
        calls = seam.records[0]["calls"]
        assert [(c["purpose"], c["model"], c["effort"]) for c in calls] == [
            ("specification", config.COMPARISON_MODEL, "high"),
            ("narration", config.MODEL, config.EFFORT)]

    def test_no_keyword_sends_what_5415172_sent(self, sample):
        from src import ask, prompt, roles
        client = fakes.FakeClient(replies=[fakes.Reply(reply())])
        seam = Kept()
        ask.ask(client, sample, roles.group_controller, "Revenue by entity?", audit=seam)
        made = prompt.build(sample.registry(), roles.members_for(roles.group_controller, sample),
                            sample.dimensions().versions, "Revenue by entity?")
        assert client.calls == [made.request]
        assert (client.calls[0]["model"], client.calls[0]["output_config"]["effort"]) == (
            config.MODEL, config.EFFORT)

    @pytest.mark.parametrize("model, effort", [("another-model", None), (None, "xhigh")])
    def test_an_unknown_model_or_effort_raises_before_anything(self, sample, model, effort):
        from src import ask, roles
        client = fakes.FakeClient(replies=[fakes.Reply(reply())])
        seam = Kept()
        with pytest.raises(ValueError):
            ask.ask(client, sample, roles.group_controller, "Revenue by entity?", audit=seam,
                    model=model, effort=effort)
        assert client.calls == [] and seam.records == []


class TestNarrationsSeams:
    def _answer(self, sample):
        from src import roles
        return sample.answer(BY_ENTITY, roles.group_controller)

    def test_the_system_text_model_and_effort_reach_the_narration_call(self, sample):
        from src import narration, roles
        client = fakes.FakeClient(replies=[fakes.Reply(WORDS)])
        role = roles.group_controller
        narrated = narration.narrate(client, self._answer(sample), sample.registry(),
                                     roles.members_for(role, sample), role, mode="model",
                                     asks_for_a_cause=False, system="Another system text.",
                                     model=config.COMPARISON_MODEL, effort="low")
        (request,) = client.calls
        assert request["system"] == "Another system text."
        assert (request["model"], request["output_config"]["effort"]) == (
            config.COMPARISON_MODEL, "low")
        assert narrated.mode_shown == "model"
        assert (narrated.call.model, narrated.call.effort) == (config.COMPARISON_MODEL, "low")

    def test_the_defaults_are_the_products_call(self, sample):
        from src import model_call, narration, roles
        role = roles.group_controller
        answer = self._answer(sample)
        client = fakes.FakeClient(replies=[fakes.Reply(WORDS)])
        narration.narrate(client, answer, sample.registry(), roles.members_for(role, sample),
                          role, mode="model", asks_for_a_cause=False)
        assert client.calls == [model_call.build_request(
            system=narration.SYSTEM, user=narration.narration_input(
                answer, sample.registry(), roles.members_for(role, sample), role),
            model=config.MODEL, effort=config.EFFORT)]

    def test_an_unknown_effort_raises_before_anything_is_sent(self, sample):
        from src import narration, roles
        role = roles.group_controller
        client = fakes.FakeClient(replies=[fakes.Reply(WORDS)])
        with pytest.raises(ValueError):
            narration.narrate(client, self._answer(sample), sample.registry(),
                              roles.members_for(role, sample), role, mode="model",
                              asks_for_a_cause=False, effort="max")
        assert client.calls == []

    def test_ask_names_none_of_them(self):
        import inspect

        from src import ask
        source = inspect.getsource(ask._asked)
        call = source[source.index("narration.narrate("):]
        call = call[:call.index(")") + 1]
        assert "system=" not in call and "model=" not in call and "effort=" not in call


class TestTheFakeTakesEitherModelAndTheThreeEfforts:
    @pytest.mark.parametrize("model", [config.MODEL, config.COMPARISON_MODEL])
    @pytest.mark.parametrize("effort", ["low", "medium", "high"])
    def test_either_model_with_any_of_the_three_efforts(self, model, effort):
        client = fakes.FakeClient(replies=[fakes.Reply("Ready.")])
        client.messages.create(model=model, max_tokens=config.MAX_TOKENS, system="s",
                               messages=[], output_config={"effort": effort})
        assert client.refused == []

    @pytest.mark.parametrize("effort", ["xhigh", "max", "none"])
    def test_another_effort_is_refused(self, effort):
        client = fakes.FakeClient(replies=[fakes.Reply("Ready.")])
        with pytest.raises(fakes.FakeClientRefused, match="effort"):
            client.messages.create(model=config.MODEL, max_tokens=config.MAX_TOKENS,
                                   system="s", messages=[], output_config={"effort": effort})


class TestThePinsHold:
    def test_the_schema_and_the_system_texts(self, sample):
        from src import narration, prompt, roles
        loaded, versions = sample.registry(), sample.dimensions().versions
        assert prompt.sha256(prompt.canonical(prompt.schema(loaded, versions))) == SCHEMA_SHA256
        for role in (roles.group_controller, roles.entity_controller("AT"),
                     roles.entity_controller("ES")):
            text = prompt.system_text(loaded, roles.members_for(role, sample), versions)
            assert prompt.sha256(text) == SYSTEM_SHA256[role.view()], role.view()
        assert prompt.sha256(narration.SYSTEM) == NARRATION_SYSTEM_SHA256
