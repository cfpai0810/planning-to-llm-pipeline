"""The evaluation harness (the reviewer's Phase 4 brief; the scope's section 8).

It measures the governed question path against a golden set of 40 questions, and against a
baseline in which the model writes the SQL. It lives apart from the product: no module of
src/ or streamlit_app/ imports it, it uses src through public names alone, and the model is
still called by src/model_call.py alone (tests/test_evaluation_boundaries.py).

The golden set (part 4b):
- golden_build.py: the builder, with pandas and the oracle (a build tool, never imported by
  the harness);
- golden.json, golden.sha256 and freeze_log.md: the frozen set, its hash and its log;
- golden.py: the set read and checked against its hash;
- compare.py: rows compared at the precision the template writes them in;
- pairs.py: the two pairs asked, the sample and the poisoned one.
The harness (part 4c):
- plan.py: the arms and the plans; baseline.py: the model writes the SQL;
- classify.py: one class per cell; stats.py: the Wilson intervals and McNemar's test;
- results.py: the results file; adjudication.py and adjudication.jsonl: decisions by hand;
- runner.py: the cells, the waits, the cost; prices.py: the dated prices;
- score.py: the figures of a results file; pins.py: the hashes checked and recorded.
The live entry and the report (part 4d):
- live.py: python -m evaluation run, behind its pins; report.py: docs/evaluation.md;
- __main__.py: the command line (run, report, verify).
"""
