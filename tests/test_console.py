"""Offline tests for the console's pure library (plan 10-02).

No TWS, no Dash server, no file writes: every function under test takes data and returns data.
"""

import numpy as np
import pandas as pd
import pytest

from portutils.console import metrics, themes
from portutils.console.chart import holdings_value_figure, sleeve_figure

CFG = {
    "themes": [
        {"name": "Benchmarks", "colour": "#999999", "tradable": False, "sub_themes": ["US"]},
        {"name": "EM", "colour": "#00aa00", "sub_themes": ["Broad EM"]},
        {"name": "Hyperscalers", "colour": "#0000aa", "sub_themes": ["Cloud"]},
    ],
    "tickers": {
        "SPY": {"theme": "Benchmarks", "sub_theme": "US"},
        "5MVL": {"theme": "EM", "sub_theme": "Broad EM", "also": ["Hyperscalers"]},
        "MSFT": {"theme": "Hyperscalers", "sub_theme": "Cloud"},
    },
}


def _prices():
    idx = pd.bdate_range("2026-01-01", periods=6)
    return pd.DataFrame({
        # 100 -> 110 peak -> 99 trough -> 105: drawdown 99/110 - 1 = -10%
        "A": [100.0, 110.0, 104.0, 99.0, 102.0, 105.0],
        "B": [50.0, 50.0, 51.0, 52.0, 53.0, 55.0],
        "SPY": [400.0, 404.0, 408.0, 400.0, 410.0, 420.0],
        "NODATA": [np.nan] * 6,
    }, index=idx)


# ---- themes -------------------------------------------------------------------------------

def test_override_wins_and_resets_sub_theme():
    ov = themes.apply_override({}, "5MVL", "Hyperscalers")
    tm = themes.effective_theme_map(CFG, ov).set_index("ticker")
    assert tm.at["5MVL", "theme"] == "Hyperscalers"
    # The old sub-theme belonged to EM and must not follow the ticker.
    assert tm.at["5MVL", "sub_theme"] == ""
    assert tm.at["5MVL", "colour"] == "#0000aa"


def test_apply_override_does_not_mutate_input():
    before = {"MSFT": {"theme": "EM", "sub_theme": ""}}
    after = themes.apply_override(before, "MSFT", "Hyperscalers", "Cloud")
    assert before["MSFT"]["theme"] == "EM"
    assert after["MSFT"] == {"theme": "Hyperscalers", "sub_theme": "Cloud"}


def test_unknown_ticker_and_unknown_theme_fall_to_unclassified():
    tm = themes.effective_theme_map(CFG, {"MSFT": {"theme": "Typo"}}, extra_tickers=["ZZZ"])
    tm = tm.set_index("ticker")
    assert tm.at["ZZZ", "theme"] == themes.UNCLASSIFIED
    assert tm.at["MSFT", "theme"] == themes.UNCLASSIFIED
    # Unclassified renders last.
    assert themes.theme_order(CFG)[-1] == themes.UNCLASSIFIED


def test_group_map_in_display_order():
    gm = themes.group_map(themes.effective_theme_map(CFG))
    assert list(gm) == ["Benchmarks", "EM", "Hyperscalers"]


# ---- metrics ------------------------------------------------------------------------------

def test_period_metrics_on_hand_built_series():
    p = _prices()
    m = metrics.period_metrics(p, p.index[0], p.index[-1])
    assert m.at["A", "total_return"] == pytest.approx(0.05)
    assert m.at["A", "max_drawdown"] == pytest.approx(99 / 110 - 1)
    assert m.at["A", "peak"] == 110.0
    assert m.at["A", "peak_date"] == p.index[1]
    assert m.at["A", "last_price"] == 105.0


def test_drawdown_peak_resets_at_window_start():
    p = _prices()
    # Starting at the 104 bar, the earlier 110 peak is outside the window.
    m = metrics.period_metrics(p, p.index[2], p.index[-1])
    assert m.at["A", "max_drawdown"] == pytest.approx(99 / 104 - 1)


def test_missing_data_stays_nan():
    p = _prices()
    m = metrics.book_metrics(p, {"NODATA": 10, "A": 1}, p.index[0], p.index[-1])
    assert np.isnan(m.at["NODATA", "total_return"])
    assert np.isnan(m.at["NODATA", "value"])
    assert np.isnan(m.at["NODATA", "unrealised_pnl"])


def test_book_metrics_value_weight_pnl():
    p = _prices()
    m = metrics.book_metrics(p, {"A": 10, "B": 20}, p.index[0], p.index[-1], realised={"B": 5.0})
    assert m.at["A", "value"] == 1050.0
    assert m.at["B", "value"] == 1100.0
    assert m.at["A", "weight"] + m.at["B", "weight"] == pytest.approx(1.0)
    assert m.at["A", "unrealised_pnl"] == pytest.approx(50.0)
    assert m.at["B", "realised_pnl"] == 5.0
    # Watch-only: no weight.
    assert np.isnan(m.at["SPY", "weight"])


def test_theme_rollup_weights_by_start_value_and_equal_weights_watch_only():
    p = _prices()
    tm = pd.DataFrame({"ticker": ["A", "B", "SPY"], "theme": ["X", "X", "Bench"]})
    m = metrics.book_metrics(p, {"A": 10, "B": 20}, p.index[0], p.index[-1])
    r = metrics.theme_rollup(m, tm)
    # Start values 1000 and 1000 -> equal weights here; returns 5% and 10%.
    assert r.at["X", "total_return"] == pytest.approx(0.075)
    assert r.at["X", "value"] == 2150.0
    # Watch-only theme: equal-weighted return, no value.
    assert r.at["Bench", "total_return"] == pytest.approx(0.05)
    assert np.isnan(r.at["Bench", "value"])


# ---- chart --------------------------------------------------------------------------------

def test_every_trace_starts_at_zero_after_start_change():
    p = _prices()
    tm = pd.DataFrame({"ticker": ["A", "B", "SPY"], "theme": ["X", "Y", "Benchmarks"],
                       "order": [1, 2, 0]})
    for start in (p.index[0], p.index[2]):
        fig = sleeve_figure(p, {"A": 0.5, "B": 0.5}, tm, start, p.index[-1])
        assert len(fig.data) == 4  # X, Y, book total, SPY benchmark
        for tr in fig.data:
            assert tr.x[0] == start
            assert tr.y[0] == pytest.approx(0.0)


def test_chart_total_equals_sum_of_themes():
    p = _prices()
    tm = pd.DataFrame({"ticker": ["A", "B"], "theme": ["X", "Y"], "order": [0, 1]})
    fig = sleeve_figure(p, {"A": 0.6, "B": 0.4}, tm, p.index[0], p.index[-1], benchmark=None)
    x, y, total = fig.data
    assert x.y[-1] + y.y[-1] == pytest.approx(total.y[-1])


# ---- suggestions --------------------------------------------------------------------------

from pathlib import Path  # noqa: E402

import yaml  # noqa: E402

from portutils.console.suggestions import load_suggestions  # noqa: E402

FIXTURE = Path(__file__).resolve().parents[1] / "app" / "demo" / "suggested_orders.yaml"


def test_demo_fixture_loads_and_option_row_parses():
    rows = load_suggestions(yaml.safe_load(FIXTURE.read_text(encoding="utf-8")))
    assert rows and all(r.demo for r in rows)
    es = {r.id: r for r in rows}["es-dec26-7300p"]
    assert es.sec_type == "FOP"
    assert es.instrument == "ES Dec18'26 7300 P"
    # Value carries the ES multiplier of 50: 1 contract x 42.50 points x 50.
    assert es.value == pytest.approx(2125.0)
    assert "VIX" in es.trigger


def test_missing_required_field_raises():
    with pytest.raises(ValueError, match="missing"):
        load_suggestions({"orders": [{"id": "x", "symbol": "X"}]})


def test_duplicate_id_raises():
    row = {"id": "x", "symbol": "X", "instrument": "X", "units": 1, "price": 1,
           "start_weight": 0, "suggested_weight": 0.01, "end_weight": 0.01, "reason_short": "r"}
    with pytest.raises(ValueError, match="duplicate"):
        load_suggestions({"orders": [row, dict(row)]})


# ---- watch list rendering (checkpoint additions: columns, sort, filter) --------------------

import sys  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from components.watchlist import build_watchlist  # noqa: E402


def _wl(**kw):
    p = _prices()
    tm = themes.effective_theme_map(CFG, extra_tickers=["A", "B"])
    tm.loc[tm["ticker"].isin(["A", "B", "NODATA"]), "theme"] = "EM"
    m = metrics.book_metrics(p.reindex(columns=["A", "B", "SPY", "NODATA", "5MVL", "MSFT"]),
                             {"A": 10, "B": 20}, p.index[0], p.index[-1])
    return build_watchlist(m, metrics.theme_rollup(m, tm), metrics.portfolio_overview(m), tm,
                           themes.theme_order(CFG), themes.theme_colours(CFG),
                           themes.tradable_themes(CFG), **kw)


def _tickers(body):
    out = []
    for grp in body[2:]:
        out += [c.to_plotly_json()["props"].get("data-ticker") for c in grp.children[1:]]
    return out


def test_hidden_columns_are_not_rendered():
    head = _wl(visible=["total_return", "theme"])[0]
    # Each header cell is [sort label, ⋮ menu, resize handle].
    assert [c.children[0].children for c in head.children] == ["Symbol", "TR", "Theme"]


def test_sort_within_theme_with_missing_last():
    em = [t for t in _tickers(_wl(sort={"col": "total_return", "dir": "desc"}))
          if t in ("A", "B", "5MVL")]
    # B +10% before A +5%; 5MVL has no data and sinks to the bottom.
    assert em == ["B", "A", "5MVL"]


def test_filter_drops_unmatched_rows_and_empty_groups():
    body = _wl(query="cloud")
    assert _tickers(body) == ["MSFT"]
    assert len(body) == 3  # header, overview, one group


def test_column_filter_min_on_displayed_percent():
    # "TR at least 7" means 7%: only B (+10%) survives in EM, and no-data rows fail the bound.
    em = [t for t in _tickers(_wl(filters={"total_return": {"min": 7}})) if t]
    assert em == ["B"]


def test_text_column_filter_and_value_units():
    body = _wl(filters={"theme": {"text": "hyper"}})
    assert _tickers(body) == ["MSFT"]
    # Value in "% of book": A is 1050 of 2150.
    from components.watchlist import display_value
    assert display_value("value", {"value": 1050.0}, {"value": "pct"}, 2150.0) == pytest.approx(48.837, 1e-3)


def test_colour_overrides_win_and_bad_hex_is_ignored():
    c = themes.theme_colours(CFG, {"EM": "#ff00aa", "Hyperscalers": "red", "Gone": "#000000"})
    assert c["EM"] == "#ff00aa"
    assert c["Hyperscalers"] == "#0000aa"   # "red" is not #rrggbb
    assert "Gone" not in c
    with pytest.raises(ValueError):
        themes.apply_colour({}, "EM", "blue")


# ---- chart modes, units, series (checkpoint round 3) ---------------------------------------

def _tm2():
    return pd.DataFrame({"ticker": ["A", "B"], "theme": ["X", "Y"], "order": [0, 1]})


def test_stack_mode_splits_sign_and_sums_to_total():
    p = _prices()
    fig = sleeve_figure(p, {"A": 0.6, "B": 0.4}, _tm2(), p.index[0], p.index[-1],
                        mode="stack", benchmark=None)
    pos = [t for t in fig.data if t.stackgroup == "pos"]
    neg = [t for t in fig.data if t.stackgroup == "neg"]
    # A half is drawn only when it has a non-zero value (2026-12-07: all-zero halves made the
    # personal chart slow), so each leg has one or two halves, never none.
    assert {t.name for t in pos + neg} == {"X", "Y"}
    assert all(min(t.y) >= 0 for t in pos) and all(max(t.y) <= 0 for t in neg)
    total = [t for t in fig.data if t.name == "Book total"][0]
    # Positive plus negative parts of every leg, on the last bar, equal the book total.
    last = sum(t.y[-1] for t in pos) + sum(t.y[-1] for t in neg)
    assert last == pytest.approx(total.y[-1])


def test_value_bands_add_up_and_follow_the_pickers():
    # "Value £" by theme (2026-12-29): bands are plain market values, so they sum to the total.
    days = pd.date_range("2026-01-01", periods=3)
    values = pd.DataFrame({"A": [10.0, 20, 30], "B": [5.0, 0, 5], "C": [0.0, 0, 0]}, index=days)
    tm = pd.DataFrame({"ticker": ["A", "B", "C"], "theme": ["X", "Y", "Y"], "order": [0, 1, 2]})
    total = values.sum(axis=1)
    bands = [t for t in holdings_value_figure(values, total, tm).data if t.stackgroup]
    assert [t.name for t in bands] == ["X", "Y"]
    assert [sum(day) for day in zip(*(t.y for t in bands))] == total.tolist()

    def names(**kw):
        return [t.name for t in holdings_value_figure(values, total, tm, **kw).data]
    assert names(group="ticker") == ["A", "B", "Holdings value"]   # C was never held
    assert names(hidden=["B"]) == ["X", "Holdings value"]
    assert names(series=["Y"]) == ["Y", "Holdings value"]
    assert names(mode="compare") == ["Holdings value"]
    # A folder without the per-ticker file still shows the total.
    empty = holdings_value_figure(pd.DataFrame(index=days), total, tm)
    assert [t.name for t in empty.data] == ["Holdings value"]


def test_markers_carry_what_the_browser_needs(monkeypatch):
    # 2026-12-29: each marker trace is named for its own legend switch, cash movements sit on the
    # chart's reference line, and the one-box hover keeps a single date.
    import plotly.graph_objects as go
    import main  # noqa: F401  (a Dash page can only be imported once its app exists)
    from pages import portfolio as page
    days = pd.date_range("2026-01-01", periods=4)
    moves = pd.DataFrame({"Deposits": [100.0, 0], "Withdrawals": [0, 40.0], "All purchases": [60.0, 0]},
                         index=[days[0], days[2]])
    monkeypatch.setattr(page.data, "load_cash_moves", lambda p: moves)
    fig = go.Figure(go.Scatter(x=days, y=[1.0, 2, 3, 4], name="Holdings value",
                               hovertemplate=page.HOVER_DATE + "%{y}<extra></extra>"))
    page._add_cash_markers(fig, object(), [], days[0], days[-1])
    assert len(fig.data) == 1                      # off unless asked for
    page._one_box_hover(fig)
    assert fig.data[0].hovertemplate == "%{y}<extra></extra>"
    page._add_cash_markers(fig, object(), [page.CASH_MARKS], days[0], days[-1])
    marks = {t.name: t for t in fig.data[1:]}
    assert {n: t.visible for n, t in marks.items()} == {
        "Deposits": True, "Withdrawals": True, "All purchases": "legendonly"}
    assert list(marks["Withdrawals"].y) == [3.0] and marks["Withdrawals"].meta["trade"] == "cash|Withdrawals"
    # The cash switch is not a ticker, and "Trades: all" leaves it alone.
    assert page._trades_set([page.CASH_MARKS, "A"], None) == {"A"}


def test_units_usd_and_index():
    p = _prices()
    kw = dict(benchmark=None, mode="lines", series=["Book total"])
    pct = sleeve_figure(p, {"A": 1.0}, _tm2(), p.index[0], p.index[-1], units="pct", **kw).data[0]
    usd = sleeve_figure(p, {"A": 1.0}, _tm2(), p.index[0], p.index[-1], units="usd",
                        notional=1000.0, **kw).data[0]
    idx = sleeve_figure(p, {"A": 1.0}, _tm2(), p.index[0], p.index[-1], units="index", **kw).data[0]
    assert pct.y[-1] == pytest.approx(5.0)        # A: 100 -> 105
    assert usd.y[-1] == pytest.approx(50.0)       # 5% of 1,000
    assert idx.y[0] == pytest.approx(100.0) and idx.y[-1] == pytest.approx(105.0)


def test_series_filter_and_ticker_grouping():
    p = _prices()
    fig = sleeve_figure(p, {"A": 0.5, "B": 0.5}, _tm2(), p.index[0], p.index[-1],
                        group="ticker", series=["B"], benchmark=None)
    assert [t.name for t in fig.data] == ["B"]


# ---- round 4: refresh window, $ units on every numeric column, fading ----------------------

import console_data  # noqa: E402  (app/ is on sys.path above)
from components.watchlist import display_value  # noqa: E402


def test_ib_window_durations_and_end():
    today = "2026-12-06"
    # Start of last year to today: over a year, so whole years, and end '' (now).
    assert console_data.ib_window("2025-01-01", "2026-12-06", today) == ("2 Y", "")
    # A short past window: days, with an explicit UTC dash end.
    assert console_data.ib_window("2026-03-01", "2026-03-31", today) == ("31 D", "20260331-23:59:59")


def test_dollar_units_for_tr_drawdown_and_weight():
    p = _prices()
    m = metrics.book_metrics(p, {"A": 10}, p.index[0], p.index[-1]).loc["A"].to_dict()
    assert display_value("total_return", m, {"total_return": "usd"}) == pytest.approx(50.0)
    # A fell 110 -> 99 inside the window: 10 units x -11.
    assert display_value("max_drawdown", m, {"max_drawdown": "usd"}) == pytest.approx(-110.0)
    assert display_value("weight", m, {"weight": "usd"}) == pytest.approx(1050.0)
    # Percent remains the default.
    assert display_value("total_return", m, {}) == pytest.approx(5.0)


def test_rows_show_on_off_markers_not_fading():
    # 10-02.1: a green tick marker when on the chart, a "+" when not; no faded rows any more.
    body = _wl(shown_tickers={"A"}, chartable={"A", "B"})
    rows = {r.to_plotly_json()["props"].get("data-ticker"): r for g in body[2:] for r in g.children[1:]}
    box = lambda tk: rows[tk].children[0].children[0]  # noqa: E731
    assert box("A").className == "cmp-box on" and box("A").children == "✓"
    assert box("B").className == "cmp-box" and box("B").children == "+"
    assert "faded" not in rows["B"].children[0].className


# ---- 10-02.1 / 10-02.2: views, portfolios, drift_weights, compare, overlays ----------------

from portutils.analysis.performance import drift_weights, simulate_weights  # noqa: E402
from portutils.console import portfolios as P, views as V  # noqa: E402
from portutils.console.chart import compare_figure  # noqa: E402


def _rets():
    idx = pd.bdate_range("2026-01-01", periods=140)
    rng = np.random.default_rng(0)
    return pd.DataFrame(rng.normal(0, 0.01, (140, 3)), index=idx, columns=["X", "Y", "Z"])


def test_drift_weights_equal_targets_qe_matches_simulate_weights():
    r = _rets()
    a = drift_weights(r, {"X": 1 / 3, "Y": 1 / 3, "Z": 1 / 3}, "QE")
    b = simulate_weights(r, "QE")
    assert np.allclose(a.values, b.values.astype(float))


def test_drift_weights_buy_and_hold_drifts_and_daily_is_constant():
    r = _rets()
    bh = drift_weights(r, {"X": 0.5, "Y": 0.5}, None)
    assert bh.iloc[0].tolist() == [0.5, 0.5] and not np.allclose(bh.iloc[-1], [0.5, 0.5])
    d = drift_weights(r, {"X": 0.6, "Y": 0.6}, "D")
    assert np.allclose(d.values, 0.6)  # gross 1.2 kept: leverage is not renormalised away


def test_library_loads_builtin_and_user_and_rejects_bad_entries():
    lib = P.load_library({"hedge": {"A": 0.5}}, {"mine": {"targets": {"A": 1}, "rebalance": "ME"},
                                                  "pers": {"weights_file": "w.csv"}})
    assert lib["hedge"].builtin and lib["hedge"].rebalance == "D"
    assert lib["mine"].simple and lib["pers"].kind == "weight_path" and not lib["pers"].simple
    with pytest.raises(ValueError, match="bad"):
        P.load_library({}, {"bad": {"targets": {"A": "x"}}})
    with pytest.raises(ValueError, match="clashes"):
        P.load_library({"hedge": {"A": 1}}, {"hedge": {"targets": {"A": 1}}})
    eq = P.equal_weight("eq", ["A", "B", "A"])
    assert eq.targets == {"A": 0.5, "B": 0.5}


def test_views_default_protected_and_round_trip():
    vs = V.load_views({"views": [{"name": "Tech", "mode": "compare", "compare": ["MSFT"],
                                  "mode_bad": 1}]})
    # The user's views follow every built-in view (the default, then the 10-05 hedge views).
    mine = vs[len(V.BUILTIN_VIEWS)]
    assert vs[0].name == V.DEFAULT_NAME and mine.compare == ["MSFT"]
    assert V.user_views_dict(vs) == {"views": [V.to_dict(mine)]}
    with pytest.raises(ValueError):
        V.load_views({"views": [{"name": V.DEFAULT_NAME}]})
    changed = V.from_dict({**V.to_dict(V.DEFAULT_VIEW), "mode": "lines"})
    assert V.is_modified(V.DEFAULT_VIEW, changed)


def test_compare_lines_start_at_zero_and_overlays_are_never_bands():
    p = _prices()
    tm = _tm2()
    fig = compare_figure(p, ["A", "B"], tm, p.index[0], p.index[-1])
    assert [t.y[0] for t in fig.data] == [0.0, 0.0]
    st = sleeve_figure(p, {"A": 1.0}, tm, p.index[0], p.index[-1], mode="stack",
                       benchmark=None, overlays=["B"])
    ov = [t for t in st.data if t.name == "B"]
    assert len(ov) == 1 and ov[0].stackgroup is None and ov[0].line.dash == "dot"


def test_theme_config_tickers_are_strings_and_mappings_resolve():
    # YAML 1.1 treats unquoted ON (ON Semiconductor) as a boolean.
    from pathlib import Path
    import yaml
    cfg = yaml.safe_load((Path(__file__).resolve().parents[1] / "config/themes.yaml").read_text(encoding="utf-8"))
    themes = {t["name"]: t for t in cfg["themes"]}
    assert all(isinstance(t, str) for t in cfg["tickers"])
    for ticker, spec in cfg["tickers"].items():
        assert spec["theme"] in themes, ticker
        assert spec["sub_theme"] in themes[spec["theme"]]["sub_themes"], ticker
    assert cfg["tickers"]["ON"]["theme"] == "AI enablers"


def test_watchlist_formats_personal_currency_without_changing_percentages():
    from components.watchlist import metric_cell
    assert metric_cell("value", {"value": 1234}, {"currency": "GBP"}).children == "£1,234"
    assert metric_cell("weight", {"weight": 0.25}, {"currency": "GBP"}).children == "25.00%"


def test_instrument_names_preserve_ticker_identity_in_all_display_modes():
    from components.watchlist import instrument_row
    for mode, label in [("symbol", "NVDA"), ("both", "NVDA — Nvidia"), ("name", "Nvidia")]:
        row = instrument_row("NVDA", {}, "AI enablers", "Semiconductors", "#abc", {}, [],
                             name="Nvidia", name_mode=mode)
        button = next(c for c in row.children[0].children if getattr(c, "className", "") == "sym-name")
        assert button.children == label
        # The ticker identity rides in data- attributes (one click Store, not a pattern id).
        attrs = button.to_plotly_json()["props"]
        assert attrs["data-act"] == "focus" and attrs["data-key"] == "NVDA"
        assert button.title == "NVDA — Nvidia"


# ---------------------------------------------------------------------------
# Plans 10-08 / 10-09: the suggested-orders panel and its editor.
# ---------------------------------------------------------------------------
def test_orders_panel_reads_the_live_run_and_editor_gates_on_100(monkeypatch):
    from components import orders_panel as op
    payload = {"book": "T212 pie + puts", "status": "sent 2 order(s)", "generated_at": "2026-12-07T18:00",
               "targets": {"IGUS": 0.57, "WDEP": 0.38}, "reserve": 0.05,
               "orders": [
                   {"id": "igus-buy", "symbol": "IGUS", "instrument": "IGUS", "units": 352,
                    "price": 165.7, "start_weight": 0.0, "suggested_weight": 0.57,
                    "end_weight": 0.057, "reason_short": "'The Markets' podcast", "sec_type": "STK",
                    "status": "OK", "fires_at": "2026-12-08T09:00:00+00:00", "ack": "WORKING"},
                   {"id": "qqq-put-buy", "symbol": "QQQ", "instrument": "QQQ 20270319 P545",
                    "units": 6, "price": 8.0, "start_weight": 0.0, "suggested_weight": 0.0045,
                    "end_weight": 0.0045, "reason_short": "Own research", "sec_type": "OPT",
                    "multiplier": 100, "status": "OK"}]}
    monkeypatch.setattr(console_data, "load_live_payload", lambda session_id=None: payload)
    rows, meta = console_data.load_live_suggestions()
    assert [r.reason_short for r in rows] == ["'The Markets' podcast", "Own research"]
    assert meta["demo"] is False and rows[0].fires_at.startswith("2026-12-08")
    editor_rows, _ = op._editor_rows()
    assert {r["symbol"] for r in editor_rows} == {"IGUS", "WDEP"}
    msg, save_off, now_off = op._allocation(editor_rows)
    assert msg.startswith("fully allocated") and not save_off and not now_off
    editor_rows[0]["target_pct"] = 50.0
    msg, save_off, now_off = op._allocation(editor_rows)
    assert msg.startswith("7.00% left to allocate") and save_off and now_off


def test_orders_panel_falls_back_to_demo_before_the_first_run(monkeypatch):
    monkeypatch.setattr(console_data, "load_live_payload", lambda session_id=None: None)
    rows, meta = console_data.load_live_suggestions()
    assert meta["demo"] is True and rows and all(r.demo for r in rows)


# ---- Refresh sources (2026-12-19): IBKR first, Yahoo only fills what IBKR lacks ----

def _refresh_fakes(monkeypatch, tmp_path, ib, yh):
    import console_data as cd
    monkeypatch.setattr(cd, "MARKET_DIR", tmp_path)
    monkeypatch.setattr(cd, "_pull_ibkr", lambda *a: (ib, "" if ib is not None else "TWS not reachable"))
    monkeypatch.setattr(cd, "_pull_yahoo", lambda *a: (yh, "" if yh is not None else "Yahoo returned no bars"))
    monkeypatch.setattr(cd, "refresh_reference_levels", lambda: "rate and index levels refreshed")
    return cd


def test_refresh_keeps_ibkr_and_fills_gaps_from_yahoo(monkeypatch, tmp_path):
    days = pd.to_datetime(["2026-12-17", "2026-12-18"])
    ib = pd.DataFrame({"SPY": [700.0, np.nan]}, index=days)
    yh = pd.DataFrame({"SPY": [999.0, 727.0], "BARC": [397.0, 401.0]}, index=days)
    cd = _refresh_fakes(monkeypatch, tmp_path, ib, yh)
    ok, msg = cd.refresh_prices(["SPY", "BARC"], "2026-12-17", "2026-12-18")
    assert ok and "Yahoo fallback" in msg
    out = pd.read_csv(next(tmp_path.glob("console_prices_*.csv")), index_col="Date")
    # IBKR's 700 stays even though Yahoo says 999; Yahoo fills IBKR's empty day and BARC.
    assert out.loc["2026-12-17", "SPY"] == 700.0
    assert out.loc["2026-12-18", "SPY"] == 727.0
    assert out.loc["2026-12-18", "BARC"] == 401.0


def test_refresh_falls_back_to_yahoo_when_tws_closed(monkeypatch, tmp_path):
    yh = pd.DataFrame({"SPY": [727.0]}, index=pd.to_datetime(["2026-12-18"]))
    cd = _refresh_fakes(monkeypatch, tmp_path, None, yh)
    ok, msg = cd.refresh_prices(["SPY"], "2026-12-18", "2026-12-18")
    assert ok and "Yahoo only" in msg and "TWS not reachable" in msg


def test_refresh_with_no_source_ticked_does_nothing(monkeypatch, tmp_path):
    cd = _refresh_fakes(monkeypatch, tmp_path, None, None)
    ok, _ = cd.refresh_prices(["SPY"], sources=[])
    assert not ok and not list(tmp_path.glob("*.csv"))
