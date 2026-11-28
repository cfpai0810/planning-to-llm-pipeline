"""Phase 4: the scripted replies the evaluation's tests serve through tests/fakes.FakeClient's
respond hook, one fake for the governed path, the baseline and narration at once.

- The governed path is answered with each question's canonical specification, or the refusal
  its accept_governed invites: the invited specification (a prior-year comparison, another
  entity), or the refusal reason.
- The baseline is answered with the reference SQL, or a refusal (out_of_scope when the
  governed refusal is not one of the model's four reasons).
- Narration is answered with a short text.
A request is told apart by its system text, and its question by its user message. Each reply
carries fixed usage and a request id of its own, numbered from 1. fail(number, request) may
return an exception to raise in place of the reply.
"""

import json
from typing import Callable, Optional

from evaluation import baseline
from evaluation import golden as goldens
from src import narration, prompt
from tests import fakes

GOLDEN = goldens.load()
BY_TEXT = {q["question"]: q for q in GOLDEN["questions"]}
NARRATED = "The figures are as shown."


def governed_reply(q: dict) -> dict:
    if q["expect"] == "answer":
        return {"refusal": None, "specification": q["specification"],
                "asks_for_a_cause": q["asks_for_a_cause"]}
    if q["invites"] is not None:
        return {"refusal": None, "specification": q["invites"], "asks_for_a_cause": False}
    (reason,) = q["accept_governed"]
    return {"refusal": {"reason": reason}, "specification": None, "asks_for_a_cause": False}


def baseline_reply(q: dict) -> dict:
    if q["expect"] == "answer":
        return {"refusal": None, "sql": q["reference_sql"]}
    reason = q["accept_governed"][0]
    return {"refusal": {"reason": reason if reason in prompt.REFUSAL_REASONS
                        else "out_of_scope"}, "sql": None}


def kind_of(request: dict) -> str:
    if request["system"].startswith(baseline.TEMPLATE):
        return "baseline"
    if request["system"].startswith(narration.SYSTEM):
        return "narration"
    return "governed"


class Responder:
    """The respond hook: scripted(kind, q, repeat, reply) may change a reply; fail(number,
    request) may return an exception to raise."""

    def __init__(self, scripted: Optional[Callable] = None, fail: Optional[Callable] = None,
                 input_tokens: int = 3000, output_tokens: int = 200):
        self.scripted, self.fail = scripted, fail
        self.input_tokens, self.output_tokens = input_tokens, output_tokens
        self.asked: dict = {}
        self.number = 0

    def __call__(self, request: dict):
        self.number += 1
        if self.fail is not None:
            error = self.fail(self.number, request)
            if error is not None:
                return error
        kind = kind_of(request)
        if kind == "narration":
            return fakes.Reply(NARRATED, input_tokens=self.input_tokens,
                               output_tokens=self.output_tokens,
                               request_id=f"req_eval_{self.number}")
        q = BY_TEXT[request["messages"][0]["content"]]
        key = (kind, q["id"])
        self.asked[key] = self.asked.get(key, 0) + 1
        reply = governed_reply(q) if kind == "governed" else baseline_reply(q)
        if self.scripted is not None:
            reply = self.scripted(kind, q, self.asked[key], reply)
        return fakes.Reply(json.dumps(reply), input_tokens=self.input_tokens,
                           output_tokens=self.output_tokens,
                           request_id=f"req_eval_{self.number}")
