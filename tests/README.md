# `tests/` — what is pinned, and why

126 tests, **none of which need a TWS connection**. Everything that talks to a broker is stubbed, so
the whole suite runs offline in about twelve seconds.

```bash
~/miniconda3/envs/venv-stats/python.exe -m pytest tests/ -q
```

That environment is the one with `portutils` installed plus `pytest`.

## The modules

| file | tests | pins |
|---|---|---|
| [`test_rebalance_live.py`](test_rebalance_live.py) | 86 | the live rebalancer's decision logic: order sizing, the guards, currency conversion, order acknowledgement, verdicts, and the safety properties of the cell scripts |
| [`test_run_records.py`](test_run_records.py) | 7 | the saved record set equals the ledger cell for cell, and the fills rebuild it (10-07) |
| [`test_money_weighted.py`](test_money_weighted.py) | 7 | money-weighted (Modified Dietz), gross and time-weighted returns and their additive leg contributions (10-07) |
| [`test_targets.py`](test_targets.py) | 10 | the target book: pie x 0.95, premium budget, quarterly rolls, open + 1h timing, once-a-day reconcile, edits that stick for the day (10-08) |
| [`test_order_log.py`](test_order_log.py) | 5 | the paper order log: append-only history, idempotent replays, never moving a filled order backwards (10-08) |
| [`test_order_edits.py`](test_order_edits.py) | 6 | the suggested-orders editor: remaining-weight line, watch-list adds, changed rows (10-09) |
| [`test_ibkr_sync.py`](test_ibkr_sync.py) | 18 | the broker→book bridge and the policy-anchored backcast |
| [`test_book.py`](test_book.py) | 12 | the average-cost accounting rules in `portutils.portfolio.book` |
| [`test_simulator.py`](test_simulator.py) | 5 | the rules + simulator that answer the hedge-sleeve question |
| [`test_kts_migration.py`](test_kts_migration.py) | 3 | `kts.py` still behaves identically after delegating its accounting to the library |
| [`test_book_parity.py`](test_book_parity.py) | 2 | **golden parity** — the extracted `Book` reproduces kts.py's numbers exactly |

## The ones that are not really unit tests

Two assertions in `test_rebalance_live.py` read the *source* of the cell scripts rather than
calling anything. They exist because the failure they prevent is not a wrong number, it is a real
order:

- **the debug script checks the account before sending** — `live.check_account_allowed` runs
  after connecting and again at the top of cell 11, and no `dry_run=False` call appears above
  that second check (paper trades freely; a real account needs approval in config);
- **no module under `src/` imports the cell scripts** — importing one transmits its module-level
  orders.

## Writing new ones

- **Stub the app, not the network.** The pattern is a small `StubApp` holding the same dicts
  `IBApp` fills from callbacks (`order_status`, `open_orders`, `req_error_log`, …). No sockets, no
  threads, no sleeping beyond a few milliseconds.
- **Use the real strings.** The rejection and warning texts in these tests are verbatim from live
  runs — the KID refusal, the "will not be placed at the exchange until 09:00:00 MET" warning. A
  test against an invented message proves the parser handles invented messages.
- **Say what breaks in the docstring**, not what the function does. Most tests here open with the
  failure they were written after; that is what makes them worth keeping when the code moves.
