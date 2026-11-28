"""Phase 4c: the runner's pieces (the reviewer's Phase 4 brief, 4.4): the watched client passes
model_call's request on unchanged and makes no call of its own; the waits and their order;
a results file of another plan or other pins is not resumed; the narration states."""

import anthropic
import httpx
import pytest

from evaluation import runner
from src import model_call, narration
from tests import fakes


def rate_limited(retry_after=None):
    headers = {} if retry_after is None else {"retry-after": retry_after}
    return anthropic.RateLimitError("rate limited", response=httpx.Response(
        429, request=fakes.REQUEST, headers=headers),
        body={"type": "error", "error": {"type": "rate_limit_error",
                                         "message": "Number of requests has exceeded your rate "
                                                    "limit."}})


class TestTheWatchedClient:
    def test_it_passes_the_request_on_unchanged(self):
        inner = fakes.FakeClient(replies=[fakes.Reply("Ready.")])
        watched = runner.Watched(inner)
        result = model_call.call_model(watched, system="s", user="u")
        assert inner.calls == [model_call.build_request(system="s", user="u")]
        assert result.ok and result.text == "Ready." and watched.calls == 1

    def test_it_makes_no_call_of_its_own(self):
        inner = fakes.FakeClient(replies=[])
        runner.Watched(inner)
        assert inner.calls == []

    def test_it_notes_the_retry_after_and_the_apis_message(self):
        inner = fakes.FakeClient(replies=[rate_limited("45")])
        watched = runner.Watched(inner)
        result = model_call.call_model(watched, system="s", user="u")
        assert result.code == "rate_limited"
        assert watched.retry_after() == 45.0
        assert watched.said() == "Number of requests has exceeded your rate limit."

    @pytest.mark.parametrize("value", [None, "soon", "-3", "0", "inf", "nan"])
    def test_no_usable_retry_after_is_nought(self, value):
        watched = runner.Watched(fakes.FakeClient(replies=[rate_limited(value)]))
        model_call.call_model(watched, system="s", user="u")
        assert watched.retry_after() == 0.0

    @pytest.mark.parametrize("message", ["request req_fake failed", "key sk-xyz",
                                         "bad\x07bell", ""])
    def test_a_message_that_could_carry_an_id_or_a_key_is_not_passed_on(self, message):
        error = anthropic.AuthenticationError("no", response=httpx.Response(
            401, request=fakes.REQUEST), body={"error": {"message": message}})
        watched = runner.Watched(fakes.FakeClient(replies=[error]))
        model_call.call_model(watched, system="s", user="u")
        assert watched.said() is None


class TestTheConstants:
    def test_the_waits_and_the_codes(self):
        assert runner.WAITS == (30, 60, 120)
        assert runner.RETRIED == ("rate_limited", "service_unavailable")
        assert runner.STOPS == ("key_rejected", "key_forbidden", "billing_problem",
                                "model_not_found", "bad_request")

    def test_the_l1_text_adds_one_last_sentence(self):
        assert runner.SYSTEM_L1 == narration.SYSTEM + " " + runner.L1_SENTENCE
        assert runner.L1_SENTENCE == ("Write each direction word in brackets straight after its "
                                      "number, as in -2.3 percentage points (adverse).")
        assert "-2.3" in runner.SYSTEM_L1 and chr(0x2212) not in runner.SYSTEM_L1

    def test_the_unnamed_flag_is_the_checks_own_sentence(self):
        from src import checks
        flags = checks.numeric_flags("It was 5 EUR.", [], currency="EUR", strict_names=True)
        assert flags and all(f.reason.endswith(runner.UNNAMED) for f in flags)
        assert not any(f.reason.endswith(runner.UNNAMED) for f in checks.numeric_flags(
            "It was 5 EUR.", [], currency="EUR"))


class TestNarrationStates:
    @pytest.mark.parametrize("mode, failure, state", [("model", None, "shown"),
                                                      ("template", None, "withheld"),
                                                      ("template", "rate_limited",
                                                       "unavailable")])
    def test_the_state(self, mode, failure, state):
        narrated = narration.Narrated("model", mode, "text", failure=failure)
        assert runner.narration_state(narrated) == state
