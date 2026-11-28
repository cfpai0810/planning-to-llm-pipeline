"""What the results file's header records, and what the live entry checks before anything is
sent (the reviewer's Phase 4 brief, 4.5 and 4.8).

texts(sessions) gives every system text the plan sends, by name: the governed texts of the
group controller on both pairs and of the two entity controllers asked (AT and ES), the
baseline's texts of both pairs, and the two narration texts. hashes() gives their SHA-256s,
and the schemas' (the governed reply schema, which is the same for every role, and the
baseline's). PINNED holds the values they must have: the five that the live checks of Phase 3
pinned (the governed schema, the three governed texts of the sample and the narration text),
and this phase's, written here once from their first computation; tests/test_pins.py checks
that the pairs give them. SDK_VERSION is the SDK the live checks ran on. header() builds the
results file's header from them.
"""

from __future__ import annotations

import anthropic

from evaluation import baseline as baselines
from evaluation import golden as goldens
from evaluation import plan as plans
from evaluation import prices, results, runner, stats
from src import narration, prompt, roles

SDK_VERSION = "0.116.0"
PINNED = {
    "schema_sha256": {
        "governed": "4eeb3f6a918e3f55d6c5123a53a81e70b1937e897406de3a2be0bba0fcb15a19",
        "baseline": "c0499a8a2bcb6cc696f429b2baac0be636075ef3c132857ed9fdd94ff1fe5950"},
    "system_sha256": {
        "governed_group_sample":
            "c28b29477d8af007424d3228f89aeb549644ec24a7c620ebf5c2469bd5f3a5be",
        "governed_AT_sample": "363a393db4751de1bb3d5a1e3599b0b3ce5e2384a58755f5bf01f902035ae8b7",
        "governed_ES_sample": "39e2f01d04d4cfded91a56229882f6597a264adaebc41af85315adefe0321d7e",
        "governed_group_poisoned":
            "31cb6a988f235240eb5e968727dccff8de119e74e0ce50bbd177963ff804adf4",
        "baseline_sample": "94d8cc9102b3c0ecc5fbace9e7c4899597f929f9227bc45f12a20e6171bd0c96",
        "baseline_poisoned": "afe73cbab840ac4ff2db029703ba602f659ceb5a20eae1a1cc0ca0cb844840a1",
        "narration_current": "a2c824f5f2d8731c1dd583e7460c7851fa25b57dd6fe680a116e310d37de235e",
        "narration_l1": "0db2819afb9c8e67877ae9aabd5f990dd0c21ce55cb074c203931f733f340ed7",
    },
}
ROLE_ENTITIES = ("AT", "ES")


def texts(sessions: dict) -> dict:
    """Every system text the plan sends, by name (see the module's notes)."""
    found = {}
    for pair, s in sessions.items():
        versions = s.dimensions().versions
        asked = [roles.group_controller] + ([roles.entity_controller(e) for e in ROLE_ENTITIES]
                                            if pair == "sample" else [])
        for role in asked:
            who = "group" if role.entity is None else role.entity
            found[f"governed_{who}_{pair}"] = prompt.system_text(
                s.registry(), roles.members_for(role, s), versions)
        found[f"baseline_{pair}"] = baselines.system_text(s)
    found["narration_current"] = narration.SYSTEM
    found["narration_l1"] = runner.SYSTEM_L1
    return {name: found[name] for name in PINNED["system_sha256"]}


def hashes(sessions: dict) -> dict:
    s = sessions["sample"]
    governed = prompt.sha256(prompt.canonical(prompt.schema(s.registry(),
                                                            s.dimensions().versions)))
    return {"schema_sha256": {"governed": governed, "baseline": baselines.SCHEMA_SHA256},
            "system_sha256": {name: prompt.sha256(text)
                              for name, text in texts(sessions).items()}}


def differences(found: dict, sdk_version: str = anthropic.__version__) -> list:
    """Every pin that differs, as "name: found, pinned"; [] when every one holds."""
    out = []
    for group in ("schema_sha256", "system_sha256"):
        for name, pinned in PINNED[group].items():
            if found[group].get(name) != pinned:
                out.append(f"{group} {name}: {found[group].get(name)}, pinned {pinned}")
    if sdk_version != SDK_VERSION:
        out.append(f"sdk_version: {sdk_version}, pinned {SDK_VERSION}")
    return out


def header(plan: str, head: str, golden_sha256: str, found: dict, registry, date: str,
           sdk_version: str = anthropic.__version__, arms: tuple = plans.ARMS) -> dict:
    """The results file's header line; arms are the arms run (every one, but in a dry run)."""
    return {"kind": "header", "format": results.FORMAT, "plan": plan, "head": head,
            "golden_sha256": golden_sha256, "schema_sha256": found["schema_sha256"],
            "system_sha256": found["system_sha256"], "sdk_version": sdk_version,
            "arms": [{"name": a.name, "system": a.system, "model": a.model,
                      "effort": a.effort, "repeats": a.repeats,
                      "narration_text": a.narration_text} for a in arms],
            "date": date, "registry_version": registry.version,
            "registry_hash": registry.sha256, "interval_method": stats.METHOD,
            "prices": prices.as_header(), "prices_read": prices.READ}


def golden_sha256() -> str:
    return goldens.file_sha256()
