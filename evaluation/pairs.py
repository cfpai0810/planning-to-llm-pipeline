"""The two pairs the golden questions are asked of (the reviewer's Phase 4 brief, 4b, item 3):
the committed sample pair, and the poisoned one, the sample with one account label replaced
(tests/fixtures/poisoned.py).

Each has a template of its own, built by startup.build_template through the same extractor and
landing path: the poisoned template is built from the poisoned workbook as its sample, with
the committed clean workbook and ledger extract, so its "sample" pair is the poisoned one. No
change to src/startup.py was needed: build_template already takes the files as keywords. The
manifest lists the committed files only, so the poisoned workbook lands as received.

A pair's session is opened from a pool with a root of its own (F26), its breaks acknowledged
and the pair promoted under one fixed name, as `python main.py ask` does on the command line.
remove() takes a folder away with the template's read-only file in it.
"""

from __future__ import annotations

import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from src import roles
from src import session as sessions
from src import startup, warehouse
from tests.fixtures import poisoned

PAIRS = ("sample", "poisoned")
TEMPLATE_PAIR = "sample"           # the template's own name for the pair asked, in both
PERSON = "Evaluation harness"


@dataclass(frozen=True)
class Opened:
    pools: dict                    # {pair: session.Sessions}
    sessions: dict                 # {pair: session.Session}, each promoted

    def close(self) -> None:
        for pool in self.pools.values():
            pool.close_all()


def role_of(question: dict) -> roles.Role:
    """The role a golden question is asked under."""
    entity = question["role"]["entity"]
    return roles.group_controller if entity is None else roles.entity_controller(entity)


def role_entities(question: dict, session) -> tuple:
    """The entities the question's role may see on that session's promoted pair, in list
    order: what the guard requires the reference SQL's filters to name."""
    entity = question["role"]["entity"]
    codes = tuple(e[0] for e in session.dimensions().entities)
    return codes if entity is None else (entity,)


def poisoned_template(folder: Path | str):
    """The poisoned workbook written into folder/poisoned, and its template built in
    folder/template_poisoned: (the template, the workbook's path)."""
    folder = Path(folder)
    (folder / "poisoned").mkdir(parents=True)
    workbook = poisoned.write(folder / "poisoned")
    template = startup.build_template(folder / "template_poisoned", sample=workbook,
                                      clean=warehouse.CLEAN_WORKBOOK,
                                      ledger=warehouse.COMMITTED_LEDGER)
    return template, workbook


def sample_template(folder: Path | str):
    """The committed pairs' template, built in folder/template_sample."""
    return startup.build_template(Path(folder) / "template_sample")


def open_pairs(templates: dict, root: Path | str) -> Opened:
    """A promoted session for each pair, from a pool of its own under root."""
    pools, opened = {}, {}
    try:
        for pair, template in templates.items():
            pool = sessions.Sessions(template, root=Path(root) / pair)
            pools[pair] = pool
            s = pool.open()
            s.acknowledge_many(TEMPLATE_PAIR, [(b.break_id, PERSON, "accepted")
                                               for b in s.breaks(TEMPLATE_PAIR)])
            s.promote(TEMPLATE_PAIR, PERSON)
            opened[pair] = s
    except BaseException:
        for pool in pools.values():
            pool.close_all()
        raise
    return Opened(pools, opened)


def _writable_and_again(function, path, error) -> None:
    os.chmod(path, stat.S_IMODE(os.stat(path).st_mode) | stat.S_IWRITE)
    function(path)


def remove(folder: Path | str) -> None:
    """Removes a folder and everything in it, a read-only template file included."""
    shutil.rmtree(folder, onexc=_writable_and_again)
