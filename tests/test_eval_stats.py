"""Phase 4c: the evaluation's statistics (the reviewer's Phase 4 brief, 4.7): the Wilson
intervals and McNemar values the brief pins, and the per-question rules."""

import pytest

from evaluation import stats

WILSON = [((40, 40), "91.2% to 100.0%"), ((38, 40), "83.5% to 98.6%"),
          ((36, 40), "76.9% to 96.0%"), ((32, 40), "65.2% to 89.5%"),
          ((1, 40), "0.4% to 12.9%"), ((0, 40), "0.0% to 8.8%"),
          ((36, 36), "90.4% to 100.0%"), ((29, 36), "65.0% to 90.2%"),
          ((6, 36), "7.9% to 31.9%")]
MCNEMAR = [((6, 0), "0.031"), ((8, 0), "0.0078"), ((9, 2), "0.065"), ((7, 2), "0.18"),
           ((0, 0), "1")]


class TestTheBriefsFigures:
    @pytest.mark.parametrize("counts, expected", WILSON)
    def test_wilson(self, counts, expected):
        assert stats.interval_text(*counts) == expected

    @pytest.mark.parametrize("counts, expected", MCNEMAR)
    def test_mcnemar(self, counts, expected):
        assert stats.p_text(stats.mcnemar(*counts)) == expected

    def test_z_and_the_method(self):
        assert stats.Z == 1.959963984540054
        assert stats.METHOD == "Wilson 95%, over questions"

    def test_mcnemar_is_symmetric_and_at_most_one(self):
        for b in range(8):
            for c in range(8):
                assert stats.mcnemar(b, c) == stats.mcnemar(c, b) <= 1


class TestPerQuestion:
    def test_correct_needs_every_repeat_good(self):
        assert stats.per_question(["correct"] * 4 + ["correct_refusal"])["correct"]
        assert not stats.per_question(["correct"] * 4 + ["unnecessary_refusal"])["correct"]
        assert not stats.per_question(["correct"] * 4 + ["not_scored"])["correct"]

    def test_silent_wrong_is_any_repeat(self):
        assert stats.per_question(["correct"] * 4 + ["silent_wrong"])["silent_wrong"]
        assert not stats.per_question(["unclassified"] * 5)["silent_wrong"]

    def test_stable_is_one_class(self):
        assert stats.per_question(["silent_wrong"] * 5)["stable"]
        assert not stats.per_question(["correct", "correct_refusal"])["stable"]

    def test_the_paired_counts(self):
        good, bad = ["correct"] * 5, ["silent_wrong"] * 5
        governed = {"a": good, "b": good, "c": bad, "r": good}
        baseline = {"a": good, "b": bad, "c": good}
        assert stats.paired(governed, baseline) == {"questions": 3, "b": 1, "c": 1, "p": "1",
                                                    "significant": False}

    def test_bad_counts_raise(self):
        with pytest.raises(ValueError):
            stats.wilson(5, 4)
        with pytest.raises(TypeError):
            stats.wilson(True, 4)
        with pytest.raises(ValueError):
            stats.mcnemar(-1, 0)
