"""Phase 4: the evaluation package's boundaries (the reviewer's Phase 4 brief, 2, item 4).

- No module of src/ or streamlit_app/ imports evaluation, so no page and no src module can
  reach the baseline.
- evaluation uses src through its public names alone: no private name is imported or read.
- src/model_call.py stays the one place a request is built and sent: the evaluation package's
  only call of a client's messages API is runner.Watched's, which passes model_call's
  request to the client unchanged (tested in tests/test_runner.py), and only evaluation/live.py
  builds a client, in client_for.
- The harness imports no pandas, no openpyxl and not the oracle, and none of its modules
  imports the golden builder, which alone uses them; the poisoned fixture's builder uses the
  standard library alone. No evaluation module holds a model identifier, imports DuckDB or
  imports the query parser.
"""

import ast
import sys
from pathlib import Path

from tests.test_boundaries import MODEL_ID, client_builds, imports_of, model_calls

ROOT = Path(__file__).resolve().parent.parent
EVALUATION = sorted((ROOT / "evaluation").glob("*.py"))
HARNESS = [p for p in EVALUATION if p.name != "golden_build.py"]
POISONED = ROOT / "tests" / "fixtures" / "poisoned.py"


def _rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def private_uses(source: str) -> list:
    """Every private name of src a source imports or reads through an imported src module."""
    tree = ast.parse(source)
    aliases, found = set(), []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "src":
            for alias in node.names:
                if alias.name.startswith("_"):
                    found.append(f"{node.module}.{alias.name}")
                aliases.add(alias.asname or alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] == "src":
                    aliases.add(alias.asname or alias.name)
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and \
                node.value.id in aliases and node.attr.startswith("_"):
            found.append(f"{node.value.id}.{node.attr}")
    return found


class TestTheEvaluationBoundaries:
    def test_the_package_is_there(self):
        names = {p.name for p in EVALUATION}
        assert {"golden_build.py", "baseline.py", "runner.py", "live.py", "report.py"} <= names

    def test_no_page_and_no_src_module_imports_evaluation(self):
        found = [_rel(p) for folder in ("src", "streamlit_app")
                 for p in sorted((ROOT / folder).rglob("*.py"))
                 if any(n.split(".")[0] == "evaluation"
                        for n in imports_of(p.read_text(encoding="utf-8")))]
        assert found == []

    def test_src_is_used_through_its_public_names(self):
        found = {_rel(p): private_uses(p.read_text(encoding="utf-8")) for p in EVALUATION}
        assert {k: v for k, v in found.items() if v} == {}

    def test_the_walker_sees_a_private_use(self):
        assert private_uses("from src import audit\naudit._sha256({})\n") == ["audit._sha256"]
        assert private_uses("from src.audit import _sha256\n") == ["src.audit._sha256"]

    def test_the_one_call_is_the_forwarders(self):
        calls = {_rel(p): model_calls(p.read_text(encoding="utf-8")) for p in EVALUATION}
        assert {k: v for k, v in calls.items() if v} == {
            "evaluation/runner.py": ["self._client.messages.create"]}

    def test_only_live_builds_a_client(self):
        builds = {_rel(p): client_builds(p.read_text(encoding="utf-8")) for p in EVALUATION}
        assert {k: v for k, v in builds.items() if v} == {
            "evaluation/live.py": ["anthropic.Anthropic"]}

    def test_the_harness_imports_no_pandas_and_not_the_builder(self):
        banned = ("pandas", "openpyxl", "tests.oracle", "evaluation.golden_build")
        found = {_rel(p): sorted(n for n in imports_of(p.read_text(encoding="utf-8"))
                                 if any(n == b or n.startswith(b + ".") for b in banned))
                 for p in HARNESS}
        assert {k: v for k, v in found.items() if v} == {}

    def test_the_poisoned_fixture_uses_the_standard_library_alone(self):
        names = imports_of(POISONED.read_text(encoding="utf-8"))
        assert all(n.split(".")[0] in sys.stdlib_module_names or n == "__future__"
                   or n.startswith("__future__.") for n in names), names

    def test_no_model_identifier_no_engine_and_no_parser(self):
        for path in EVALUATION:
            text = path.read_text(encoding="utf-8")
            assert not MODEL_ID.search(text), _rel(path)
            names = {n.split(".")[0] for n in imports_of(text)}
            assert not names & {"duckdb", "sqlglot"}, _rel(path)
