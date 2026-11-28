# Glossary

One language for the pipeline, wherever a reader meets it: the README and
these docs, the command line, the code's comments, docstrings and messages,
the SQL files, and the comments and docstrings of the tests.

`TestGlossary` (`tests/test_glossary.py`) reads all of that text and fails if
a retired variant comes back. Each term below lists the variants it retires.

| Term | Meaning | Retired |
|---|---|---|
| **batch** | One file as the pipeline read and landed it. Its id is the first 16 hex digits of the file's SHA-256, so the same bytes are always the same batch. | dataset, data set, data load |
| **batch record** | What a batch says about its file: its name, SHA-256 and size, its sheets and their visibility, its creator, its times, the application that saved it, how it was calculated, and the targets of its links to other workbooks. Facts about the file, never findings. | |
| **break** | What a control or reconcile reports: typed, with a stable id, a severity, a location, a message made from a fixed template, and its evidence. | discrepancy, mismatch, reconciling item, exception item |
| **control** | One of the five examinations of a workbook: structure, calculation state, formula integrity, totals, and hidden content and links. | |
| **check** | What `main.py check` does: lands a workbook and a ledger in a temporary warehouse, runs the five controls and reconcile, prints each batch record and every break, and promotes nothing. | |
| **reconcile** | To set what was read against what landed (source against raw), and the workbook's Actual block against the ledger. | |
| **acknowledge** | For a named person to mark one break of a pair accepted, dismissed or investigated. | sign off, sign-off, approve a break |
| **acknowledgement** | The row an acknowledgement appends: the pair, the break, the person, the action, an optional note and the time. A repeat appends; nothing is overwritten. | |
| **pair** | A plan batch with the ledger batch it was reconciled against: what is acknowledged and promoted. | |
| **promote** | To record, under a named person, that a pair is the current one; the facts are rebuilt from it. Refused while any of its breaks has no acknowledgement. | go live, make live, publish a batch, release a batch |
| **promotion** | The row a promotion appends: the pair, the person who promoted it and the time, and the person and time of its last acknowledgement if it had any. The latest promotion is current until the next. | |
| **plan** | The planning workbook's figures: its Actual, Budget and Forecast blocks, which `fact_plan` holds. The file itself is the planning workbook. | plan file, planning file |
| **Actual** | The version of what happened: the workbook's Actual block, January to June as typed in, and the ledger's figures, which `fact_actual_erp` holds apart from the plan. | |
| **Budget** | The version set before the year: twelve months, calculated by formulas from its drivers. | AOP, annual operating plan |
| **Forecast** | The version updated during the year: twelve months, calculated by formulas from its own drivers. | outlook, latest estimate |
| **version** | Actual, Budget or Forecast: the block a figure comes from. A generic export calls it a scenario (`docs/export_contract.md`). | scenario |
| **entity** | A company of the group, by its code on Lists: ES, AT or DE. | business unit, subsidiary, legal entity, company code |
| **account** | A code on Lists, with its name, parent, section, polarity, unit, ledger sign and kind. | GL account, GL code, nominal code, nominal account |
| **line item** | A row of a plan block. Its label is matched to an account's name on Lists. | |
| **period** | A month, as text of the form 2026-06. FY2026 heads the total column; it is not a period of the facts. | time period, fiscal period, posting period |
| **ledger** | The ledger extract: one CSV line per entity, period and account code, in ledger sign. | ERP actuals, ERP extract, ERP file, general ledger, trial balance |
| **ledger sign** | The sign as the ledger holds it: debit positive, so revenue is negative. Lists gives each account's. | |
| **presentation sign** | The sign a reader sees: revenue and costs both positive. `dim_account` holds the factor, 1 or -1, that turns ledger sign into it. | reporting sign, display sign, natural sign |
| **star schema** | The warehouse's dimensions (`dim_version`, `dim_time`, `dim_entity`, `dim_account`) and facts (`fact_plan`, `fact_actual_erp`), built from the promoted pair only. | data mart |
| **metric** | A figure the registry defines, by its id: a formula over accounts on Lists, a kind (flow, stock or ratio), a unit, a polarity, and the groupings, filters and comparisons it allows. Every question asks for one metric. | KPI, key performance indicator |
| **registry** | `registry/metrics.toml`: the finance-owned definitions of the metrics, with a version, a changelog naming who approved each version, and a lock. Its SHA-256 is in every answer's provenance. | |
| **specification** | A question as eight fields: metric, version, dimensions, filters, period, comparison, sort and limit. In Phase 3 a model writes it; it is never SQL. | |
| **validate** | To check a specification against the registry, the promoted pair's members and the role, in a fixed order, and give it back with canonical names, or refuse it with an outcome. | |
| **compile** | To turn a validated specification into one SELECT, from fixed templates and the registry's formulas, with the role's entities injected. | |
| **guard** | The check every compiled query passes before it runs: one SELECT of the allowed tables, with the role's filter in place. A second line behind the compiler's fixed templates. | |
| **role** | Who asks: a group controller sees every entity; an entity controller sees one, and every group figure is over it. | |
| **session** | One visitor's copy of the template, opened read-only between write cycles: its acknowledgements, promotion and answers are its own. | |
| **template** | The warehouse every session copies: both pairs landed, their breaks stored, nothing promoted, read-only on disk. | |
| **held** | An entity-month is held for a metric in a version when the entity has a figure for every account the metric reads; a zero is a figure, an empty cell is not. | |
| **coverage** | What an answer says about its months: those asked for, those held (with a comparison, those both versions hold), and its gaps. | |
| **gap** | An entity-month inside the held range and the window that is not held for the metric: listed in the answer, never filled with a zero. | |
| **matched months** | With a comparison, the entity-months both versions hold for the metric; only they are compared, on both sides. | |
| **closing value** | A stock's value in its closing month: the last month of the window, or of a month or quarter, that an entity in scope holds; entities without it are left out and listed as gaps. | |
| **ratio of sums** | A ratio computed on the sums of its numerator and its denominator over the entities and months asked for, never an average of ratios. | |
| **outcome** | What a question gets in place of figures: a code and one fixed sentence, which never echoes a name. | |
| **provenance** | What an answer names about its figures: the promoted pair's files and hashes, the promotion, the breaks and their acknowledgements, the registry's version and hash, the engine, and the role's view. | |
| **question** | A visitor's words, as the question path receives them: 1 to 500 characters once trimmed, with no control, format or surrogate character. The model turns it into a specification or refuses; the audit record keeps it as received, cut at 2,000 characters. | user query, free-text query |
| **refusal reason** | What the model may give in place of a specification: out_of_scope, needs_clarification, change_not_possible or currency_not_supported, each an outcome with its fixed sentence. | decline reason, rejection reason |
| **narration** | An answer in words: by default the narration template, Python's own sentences; with model narration asked for, the model's wording, shown only when the checks give it no flag. | commentary, narrative |
| **flag** | What a check finds in wording: its kind (numeric, direction or cause), the words, the figure they were read against, and why. Any flag withholds the model's wording. | violation, red flag |
| **run id** | The random id of one question: in its audit record, printed by `main.py ask`, and how `main.py replay` finds the record. | trace id, correlation id |
| **audit record** | What one question leaves, refusals and failures included: a closed set of fields, written as one line of `audit.jsonl` (the audit line) with its own SHA-256. | audit entry, audit row |
| **replay** | To ask a recorded specification again under the record's role, with no model call, and compare the outcome, the SQL hash and the result hash: same, different, not comparable or not replayable. | re-execution, playback |
| **golden set** | The questions of `evaluation/golden.json`, in groups, each with what is expected: an answer with its golden rows, or a refusal with the codes that are correct. Written after the registry was final, and frozen with its SHA-256. | eval set, benchmark suite |
| **golden answer** | What a golden question expects: its golden rows, computed without the warehouse and checked against the reference SQL and the governed path before the freeze; or, for a refusal question, the outcome codes accepted. | ground truth, gold label |
| **arm** | One way of asking the golden set, a row of the arms table: the governed path, the baseline or narration, with its model, its effort and its repeats. | treatment, test condition |
| **silent wrong answer** | Figures shown that are not the golden answer, a "no data" where the golden set has data, or an answer where a refusal was expected: wrong, and looking right. | hallucination, silent error |
| **baseline** | The evaluation's comparison: the model writes the SQL itself from the star schema, behind the same guard and connection. It lives in `evaluation/` alone. | control group, naive system |
| **adjudication** | A decision by hand on a cell's class, written to `evaluation/adjudication.jsonl` with its reason, who decided and the date, and never in the golden file. | hand grading, score override |
| **stable question** | A question whose repeats in one arm all have the same class. | consistent question, deterministic question |

## Notes

- "Finding" stays in use for what a reviewer reports on the project itself
  (a verdict's findings), and "facts about the file are never findings"
  keeps its plain meaning. What the pipeline reports is a break.
- The ledger file in `data/` keeps its name, `erp_trial_balance.csv`, and the
  fact table keeps the brief's name, `fact_actual_erp`; in prose they are the
  ledger extract and the ledger's figures.
- Two retired variants stay in two places on purpose (part 2e). The export
  contract's table of generic terms maps an export's "scenario" to the
  version. The pages' theme kit, carried from P6, names a widget the "KPI
  tile"; the pages stay stubs in Phase 2, and the widget is renamed when they
  are built. The block labelled "Scenario" in the `landed_block_short`
  fixture is data, not a term.
- The governed layer's terms (metric to provenance) were added in part 2e and
  approved by the reviewer on 11 November (D4), with the guard's entry
  reworded.
- The question path's terms (question to replay) were added in part 3e, and
  approved by the reviewer on 28 November 2026. "Template" also
  names narration's template, Python's own sentences; where the warehouse is
  not meant, the docs say "the narration template".
- The evaluation's terms (golden set to stable question) were added in part
  4d, as proposals for the reviewer.
