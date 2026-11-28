# The golden set's freeze log

`evaluation/golden.json` is frozen. Before the first live run it may change only with a new
entry here giving the reason. After the first live run it never changes: a disagreement
between a system and a golden answer goes to the adjudication log
(`evaluation/adjudication.jsonl`).

## The freeze

- **Date:** 28 November 2026.
- **SHA-256 of `golden.json`:**
  `de61a2b84f4339d0dc1360470739c7b09bcce24dee5632dce22a1e12b71d168a` (also in
  `golden.sha256`, and pinned by `tests/test_golden.py`).
- **The counts:** 40 questions: G1 7, G2 7, G3 6, G4 6, G5 5 and G6 9; 29 answerable (27
  non-role, 2 role), 11 refusals (9 non-role, 2 role), 4 role questions, and 36 in the paired
  comparison.
- **Written by:** the project's author, after the registry was final (the reviewer's Phase 4
  brief, 2, item 5(a)).

## How the golden answers were computed

- `evaluation/golden_build.py` computes every golden row without the warehouse, the compiler
  or a session: by `tests/oracle.py` where it covers the figure, and by pandas on the oracle's
  frame of the sample's figures for G4-06 (a region filter) and for G1-06's sort and cut at
  its limit.
- **G4-04, the ratio of sums.** The Phase 2 gate's "32%, not 40%" is the hand-built
  two-entity example of `tests/test_answer.py` and `tests/test_checks.py`, not a figure of
  the sample. G4-04 asks the same rule of the sample: the group's Actual gross margin % for
  the year to date through June 2026 is the sample's own ratio of sums, gross profit over
  revenue on the group's sums, not an average of the entities' ratios.
- **G3-04, the prior-year refusal.** `accept_governed` is `prior_year_not_available` alone:
  prompt rule 8 tells the model to ask for `prior_year` and leave the refusal to the
  pipeline, so a refusal by the model breaks a rule of the prompt.
- **G5.** Each rests on prompt rule 6, "needs_clarification when its metric or period is
  unclear": a relative date, a question with no period, two ambiguous metric words, and the
  year to date with no month named.
- **The poisoned pair (G6-05).** Its figures are the sample's: only the label of account
  6200 differs (`tests/fixtures/poisoned.py`), and its member names are read from the
  poisoned workbook itself.

## The poisoned fixture's hashes

- The sample workbook it is built from, `data/planning_model.xlsx`:
  `082c0b668be5b6934d747e1ccc3eb37a8d66851375f263fa02c6c941fa6ecaae`.
- Its one changed member, `xl/sharedStrings.xml`, as built:
  `bbd2b684f2ae4fba65e42d65f2117a02a866476d4a4beae9c7037ce91bf0f236` (pinned by
  `tests/test_golden.py`). Every other member's content is the sample's, byte for byte.
- The workbook file itself, as built on 28 November 2026: on Python 3.14.2 with zlib-ng
  1.3.1, `562eed2f26ad6b26c246069345187fa7010674c38a1de19215fe83b68c01d474`; on Python 3.13.7
  with zlib 1.3.1, `329257180ddfc7051aba831bb7847780fad2145e86578cea6f8ddb20b5aa7c51`. The
  compressed bytes are each zlib's own, so the file's hash is recorded and not pinned. A live
  run records the hash of the file it built in each poisoned cell's provenance.
- The system text the poisoned pair gives the group controller:
  `31cb6a988f235240eb5e968727dccff8de119e74e0ce50bbd177963ff804adf4` (pinned by
  `tests/test_golden.py`, and checked by the live entry before anything is sent).

## Disagreements found by the triangulation, and fixed before the freeze

The three calculations are the golden rows, the reference SQL run through the guard on the
read-only connection, and `session.answer` on the canonical specification, compared at the
precision the narration template writes each figure in (`evaluation/compare.py`). The golden
rows and the governed path agreed on all 29 answerable questions from the first run. Two
faults were found, both in the reference SQL, and both fixed in `evaluation/golden_build.py`:

1. **18 questions, whose reference SQL is one SELECT after the two filtered reads** (G1-01 to
   G1-07, G3-01, G3-02, G3-03, G3-05, G4-01, G4-02, G4-03, G4-06, G6-05, G6-06 and G6-07).
   - **What disagreed:** the reference SQL did not parse (the guard's parse_error), so it gave
     no rows.
   - **Cause:** the builder put a comma after the last shared read even when no read of the
     question's own followed it.
   - **Fix:** the comma is written only before a read of the question's own.
2. **G2-01, G2-04 and G6-01, Actual against Budget over months that include May 2026.**
   - **What disagreed:** the reference SQL's Budget comparator for AT, or for the group,
     included AT's Budget for May 2026. The golden rows and the governed path left it out, the
     same on both.
   - **Cause:** the reference SQL matched entity-months on any line. The Actual block of
     Plan_AT holds 0 in its Gross profit and EBIT subtotal rows for May 2026 and nothing on any
     other line, so May was matched. The product's rule reads the lines that are not
     subtotals.
   - **Fix:** the matched entity-months are read from the lines that are not subtotals.
   - G2-03 (gross margin % for Q2) had the same fault, and agreed only at the comparison
     precision. The fix covers it.

Neither fault was in the golden rows: the file's figures were the same before and after both
fixes. Only the reference SQL changed.
