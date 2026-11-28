"""The evaluation harness (the reviewer's Phase 4 brief; the scope's section 8).

It measures the governed question path against a golden set of 40 questions, and against a
baseline in which the model writes the SQL. It lives apart from the product: no module of
src/ or streamlit_app/ imports it, and it uses src through public names alone.

The golden set (part 4b):
- golden_build.py: the builder, with pandas and the oracle (a build tool, never imported by
  the harness);
- golden.json, golden.sha256 and freeze_log.md: the frozen set, its hash and its log;
- golden.py: the set read and checked against its hash;
- compare.py: rows compared at the precision the template writes them in;
- pairs.py: the two pairs asked, the sample and the poisoned one.
"""
