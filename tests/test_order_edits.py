"""Order editor tests (plan 10-09)."""

import pytest

from portutils.console.order_edits import (addable, allocation_status, changed_symbols,
                                           edited_targets)


@pytest.mark.parametrize("total, msg, full", [
    (0.945, "0.50% left to allocate", False),
    (0.95, "fully allocated", True),
    (0.955, "over-allocated by 0.50%", False),
])
def test_allocation_line_counts_the_reserve(total, msg, full):
    message, _, is_full = allocation_status({"A": total}, reserve=0.05)
    assert message == msg and is_full is full


def test_only_watch_list_tickers_not_already_listed_are_addable():
    assert addable({"SMH", "NVDA", "IGUS"}, ["IGUS"]) == ["NVDA", "SMH"]
    assert addable(set(), ["IGUS"]) == []


def test_edited_targets_are_fractions_and_blank_means_zero():
    rows = [{"symbol": "IGUS", "target_pct": 5.7}, {"symbol": "SMH", "target_pct": 2.5},
            {"symbol": "BARC", "target_pct": None}]
    assert edited_targets(rows) == pytest.approx({"IGUS": 0.057, "SMH": 0.025, "BARC": 0.0})


def test_changed_symbols_finds_edits_additions_and_removals():
    original = {"IGUS": 0.057, "WDEP": 0.0475}
    edited = {"IGUS": 0.057, "WDEP": 0.04, "SMH": 0.025}
    assert changed_symbols(original, edited) == {"WDEP", "SMH"}
