"""The evaluation's command line (the reviewer's Phase 4 brief, 4d):

    python -m evaluation run --plan pilot|full --results <file> --expect-head <sha>
                             [--pilot <file>] [--max-cost-usd 30]
    python -m evaluation report [<results file>] --out docs/evaluation.md
    python -m evaluation verify <results file>

run is the live entry (evaluation/live.py). report writes the report from the results file,
the golden file and the adjudication log; with no results file, the method alone. verify
reports each line's problems, as the audit's verify does. Exit codes: 0 done, 1 refused or
stopped, 2 a wrong option.
"""

from __future__ import annotations

import argparse
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

from evaluation import adjudication, live, report, results
from evaluation import golden as goldens


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f"evaluation: {message}")
        raise SystemExit(2)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="python -m evaluation", description="The evaluation harness.")
    commands = parser.add_subparsers(dest="command", required=True, parser_class=_Parser)
    run = commands.add_parser("run", help="the live run: the pilot, or the full plan")
    run.add_argument("--plan", required=True, choices=("pilot", "full"))
    run.add_argument("--results", required=True, type=Path)
    run.add_argument("--expect-head", required=True, dest="expect_head")
    run.add_argument("--pilot", type=Path, default=None)
    run.add_argument("--max-cost-usd", dest="max_cost", default=str(live.MAX_COST))
    made = commands.add_parser("report", help="write docs/evaluation.md")
    made.add_argument("results", nargs="?", type=Path, default=None)
    made.add_argument("--out", required=True, type=Path)
    check = commands.add_parser("verify", help="check every line of a results file")
    check.add_argument("results", type=Path)
    return parser


def _report(path, out: Path) -> int:
    try:
        golden = goldens.load()
        entries = adjudication.read()
    except goldens.GoldenChanged:
        print("report: golden.json does not have its frozen hash; nothing was written.")
        return 1
    except adjudication.AdjudicationError as refused:
        print(f"report: {refused}; nothing was written.")
        return 1
    if path is None:
        text = report.render(golden, goldens.file_sha256(), entries)
    else:
        if not path.is_file():
            print(f"report: {path.name}: there is no such file; nothing was written.")
            return 1
        verified = results.verify(path)
        if not verified.ok:
            print(f"report: {path.name} does not verify; nothing was written.")
            return 1
        if verified.header["golden_sha256"] != goldens.file_sha256():
            print(f"report: {path.name} was run on another golden file; nothing was written.")
            return 1
        text = report.render(golden, goldens.file_sha256(), entries, verified.header,
                             list(verified.cells))
    out.write_bytes(text.encode("utf-8"))
    print(f"report: wrote {out}")
    return 0


def _verify(path: Path) -> int:
    if not path.is_file():
        print(f"verify: {path.name}: there is no such file.")
        return 1
    verified = results.verify(path)
    if verified.ok:
        print(f"verify: {path.name}: {verified.lines} lines, every one verifies.")
        return 0
    for problem in verified.problems:
        print(f"verify: line {problem.line}: {problem.code}: {problem.sentence}")
    return 1


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "report":
        return _report(args.results, args.out)
    if args.command == "verify":
        return _verify(args.results)
    try:
        cap = Decimal(args.max_cost)
    except InvalidOperation:
        cap = None
    if cap is None or not cap.is_finite() or cap <= 0:
        print("run: --max-cost-usd is a positive number of US dollars.")
        return 2
    return live.run(args.plan, args.results, expect_head=args.expect_head, max_cost=cap,
                    pilot=args.pilot)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
