"""Phase 4c: the pins (the reviewer's Phase 4 brief, 4.5 and 4.8): every hash the results
file's header records and the live entry checks, computed on the two pairs and equal to
evaluation/pins.py's, the four of Phase 3's live checks among them; and the header built from
them."""

import anthropic
import pytest

from evaluation import pairs, pins, plan, prices, stats
from evaluation import golden as goldens
from tests.test_seams import NARRATION_SYSTEM_SHA256, SCHEMA_SHA256, SYSTEM_SHA256


@pytest.fixture(scope="module")
def opened(template, poisoned_template, tmp_path_factory):
    both = pairs.open_pairs({"sample": template, "poisoned": poisoned_template},
                            tmp_path_factory.mktemp("pins_pairs"))
    yield both
    both.close()


class TestThePins:
    def test_every_hash_is_the_pinned_one(self, opened):
        assert pins.hashes(opened.sessions) == pins.PINNED
        assert pins.differences(pins.hashes(opened.sessions)) == []

    def test_phase_3s_pins_are_among_them(self):
        assert pins.PINNED["schema_sha256"]["governed"] == SCHEMA_SHA256
        system = pins.PINNED["system_sha256"]
        assert (system["governed_group_sample"], system["governed_AT_sample"],
                system["governed_ES_sample"]) == (SYSTEM_SHA256["group view"],
                                                  SYSTEM_SHA256["entity view: AT"],
                                                  SYSTEM_SHA256["entity view: ES"])
        assert system["narration_current"] == NARRATION_SYSTEM_SHA256

    def test_the_sdk_is_the_pinned_one(self):
        assert anthropic.__version__ == pins.SDK_VERSION

    def test_a_difference_is_named(self, opened):
        found = pins.hashes(opened.sessions)
        found["system_sha256"]["baseline_poisoned"] = "0" * 64
        assert [d.split(":")[0] for d in pins.differences(found, "9.9.9")] == [
            "system_sha256 baseline_poisoned", "sdk_version"]

    def test_the_texts_differ_where_they_should(self, opened):
        texts = pins.texts(opened.sessions)
        assert len(set(texts.values())) == len(texts) == 8
        assert texts["narration_l1"].startswith(texts["narration_current"] + " ")


class TestTheHeader:
    def test_it_records_what_the_brief_lists(self, opened):
        found = pins.hashes(opened.sessions)
        registry = opened.sessions["sample"].registry()
        header = pins.header("pilot", "h" * 40, goldens.file_sha256(), found, registry,
                             "2026-11-28")
        assert header["plan"] == "pilot" and header["head"] == "h" * 40
        assert header["golden_sha256"] == goldens.pinned()
        assert header["schema_sha256"] == pins.PINNED["schema_sha256"]
        assert header["system_sha256"] == pins.PINNED["system_sha256"]
        assert header["sdk_version"] == anthropic.__version__
        assert [a["name"] for a in header["arms"]] == [a.name for a in plan.ARMS]
        assert (header["registry_version"], header["registry_hash"]) == (registry.version,
                                                                        registry.sha256)
        assert header["interval_method"] == stats.METHOD == "Wilson 95%, over questions"
        assert header["prices"] == prices.as_header() and header["prices_read"] == prices.READ
