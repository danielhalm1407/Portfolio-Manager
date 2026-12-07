"""The console's portfolio library (plan 10-02.2): what a portfolio IS, and its weight path.

A portfolio is one of three kinds:

  constant_mix  target weights plus a rebalance rule — None (buy-and-hold), "D" (back to target
                every bar), or "ME" / "QE" / "YE" (drift within the month / quarter / year,
                snap back after it ends). Built-in portfolios come from asset_universe.yaml's
                `portfolios:` block and default to "D", which is exactly how the console drew
                the demo book before this plan, so switching nothing changes nothing.
  weight_path   a recorded weight per ticker per date (dates x tickers), read from a CSV the
                user supplies, e.g. their personal portfolio's history. Its strategy cannot be
                edited, only viewed, because it is a record, not a rule.

  transaction_history  imported executions awaiting valuation; currently exposes invested cash
                       only. It must not be interpreted as zero weights or zero performance.

Pure: the loader takes already-parsed dicts, and a weight-path portfolio takes its frame from
the caller. Reading YAML and CSV files is the app's job.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from portutils.analysis.performance import drift_weights

REBALANCE_CHOICES = [
    (None, "Buy and hold"),
    ("D", "Daily (constant mix)"),
    ("ME", "Monthly"),
    ("QE", "Quarterly"),
    ("YE", "Yearly"),
]
REBALANCE_LABEL = {k: v for k, v in REBALANCE_CHOICES}


@dataclass
class Portfolio:
    name: str
    kind: str = "constant_mix"            # constant_mix | weight_path | transaction_history
    targets: dict = field(default_factory=dict)
    rebalance: str | None = "D"
    weights_file: str = ""
    builtin: bool = False
    history_file: str = ""
    status: str = ""
    prices_file: str = ""
    holdings_file: str = ""
    currency: str = "USD"

    @property
    def simple(self) -> bool:
        """Editable in the ⚙ Strategy panel: a target vector and a rule, nothing more."""
        return self.kind == "constant_mix"

    def describe(self) -> str:
        if self.kind == "transaction_history":
            return self.status or "Imported transactions awaiting portfolio valuation."
        if self.kind == "weight_path":
            return self.status or f"Recorded weight path from {self.weights_file or 'a file'}"
        gross = sum(self.targets.values())
        return (f"Constant mix of {len(self.targets)} instruments, gross {gross:.0%}, "
                f"rebalance: {REBALANCE_LABEL.get(self.rebalance, self.rebalance)}")


def _validate_targets(name: str, targets) -> dict:
    if not isinstance(targets, dict) or not targets:
        raise ValueError(f"portfolio {name!r}: targets must be a non-empty ticker -> weight map")
    out = {}
    for t, w in targets.items():
        try:
            out[str(t)] = float(w)
        except (TypeError, ValueError):
            raise ValueError(f"portfolio {name!r}: weight for {t!r} is not a number: {w!r}")
    return out


def load_library(builtin: dict, user: dict | None = None) -> dict[str, Portfolio]:
    """name -> Portfolio, built-ins first. A malformed USER entry raises naming it.

    builtin : asset_universe.yaml's `portfolios:` block (name -> {ticker: weight})
    user    : console_portfolios.yaml's `portfolios:` block (name -> {targets, rebalance} or
              {weights_file})
    """
    lib: dict[str, Portfolio] = {}
    for name, targets in (builtin or {}).items():
        lib[name] = Portfolio(name, targets=_validate_targets(name, targets), rebalance="D",
                              builtin=True)
    for name, spec in (user or {}).items():
        if name in lib and lib[name].builtin:
            raise ValueError(f"portfolio {name!r} clashes with a built-in portfolio of that name")
        spec = spec or {}
        if spec.get("history_file") and not spec.get("weights_file"):
            lib[name] = Portfolio(name, kind="transaction_history", rebalance=None,
                                  history_file=str(spec["history_file"]),
                                  status=str(spec.get("status") or "Awaiting portfolio valuation."))
            continue
        if spec.get("weights_file"):
            lib[name] = Portfolio(name, kind="weight_path", rebalance=None,
                                  weights_file=str(spec["weights_file"]),
                                  prices_file=str(spec.get("prices_file") or ""),
                                  holdings_file=str(spec.get("holdings_file") or ""),
                                  history_file=str(spec.get("history_file") or ""),
                                  status=str(spec.get("status") or ""),
                                  currency=str(spec.get("currency") or "USD"))
            continue
        rb = spec.get("rebalance", "QE")
        if rb not in REBALANCE_LABEL:
            raise ValueError(f"portfolio {name!r}: rebalance must be one of "
                             f"{[k for k, _ in REBALANCE_CHOICES]}, got {rb!r}")
        lib[name] = Portfolio(name, targets=_validate_targets(name, spec.get("targets")),
                              rebalance=rb)
    return lib


def equal_weight(name: str, tickers, gross: float = 1.0, rebalance: str = "QE") -> Portfolio:
    """A new user portfolio giving each ticker the same weight (the "new portfolio" default)."""
    tickers = list(dict.fromkeys(tickers))
    if not tickers:
        raise ValueError("an equal-weight portfolio needs at least one ticker")
    return Portfolio(name, targets={t: gross / len(tickers) for t in tickers}, rebalance=rebalance)


def to_spec(p: Portfolio) -> dict:
    """The YAML form of a user portfolio (what console_portfolios.yaml stores)."""
    if p.kind == "transaction_history":
        return {"history_file": p.history_file, "status": p.status}
    if p.kind == "weight_path":
        spec = {"weights_file": p.weights_file}
        for key in ("prices_file", "holdings_file", "history_file", "status"):
            if getattr(p, key):
                spec[key] = getattr(p, key)
        if p.currency != "USD":
            spec["currency"] = p.currency
        return spec
    return {"targets": dict(p.targets), "rebalance": p.rebalance}


def weight_path(p: Portfolio, rets: pd.DataFrame, recorded: pd.DataFrame | None = None):
    """(weights frame, shift_weights flag) for ReturnAttribution.

    Model weights (constant_mix) are beginning-of-period: no shift. A recorded path is read as
    POST-trade weights for each date, so it is shifted one bar, exactly the convention
    ReturnAttribution documents for weights read out of an accounting frame.
    """
    if p.kind == "transaction_history":
        raise ValueError(p.describe())
    if p.kind == "weight_path":
        if recorded is None:
            raise ValueError(f"portfolio {p.name!r}: its weight file has not been loaded")
        # Keep observations before the selected chart window and on non-market dates.
        # Reindexing straight onto rets first discards both and can erase a real holding.
        w = recorded.reindex(recorded.index.union(rets.index)).sort_index().ffill().reindex(rets.index).fillna(0.0)
        return w[[c for c in w.columns if c in rets.columns]], True
    return drift_weights(rets, p.targets, p.rebalance), False


def start_weights(p: Portfolio, rets: pd.DataFrame, recorded: pd.DataFrame | None = None) -> dict:
    """The weights on the window's first bar: what the watch list values the book at."""
    if p.kind == "weight_path":
        if recorded is None or rets.empty:
            return {}
        row = recorded[recorded.index <= rets.index[0]]
        if row.empty:
            return {}  # No future holdings before the first recorded purchase.
        row = row.iloc[-1]
        return {k: float(v) for k, v in row.items() if v}
    return dict(p.targets)
