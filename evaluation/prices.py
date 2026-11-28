"""The prices the running cost is computed at (the reviewer's Phase 4 brief, 4.4): the scope's
figures, in US dollars per million tokens, read on the date below. They are kept here and
nowhere else. The reviewer and the owner confirm them before the live run; thinking tokens
are billed as output, and the API's output_tokens counts them.
"""

from __future__ import annotations

from decimal import Decimal

import config

READ = "2026-10-20"
PER_MILLION = {config.MODEL: (Decimal("2"), Decimal("10")),
               config.COMPARISON_MODEL: (Decimal("0.10"), Decimal("0.50"))}
MILLION = Decimal(1_000_000)


def call_cost(model: str, input_tokens, output_tokens) -> Decimal:
    """One call's cost in US dollars; a call with no usage costs nothing counted."""
    price_in, price_out = PER_MILLION[model]
    return (Decimal(input_tokens or 0) * price_in
            + Decimal(output_tokens or 0) * price_out) / MILLION


def as_header() -> dict:
    """The prices as the results file's header writes them: decimal strings by model."""
    return {model: [str(p_in), str(p_out)] for model, (p_in, p_out) in PER_MILLION.items()}
