"""Which calls and speakers the Themes table shows: one set of rules for the Themes and Calls pages.

THE COLUMNS
-----------
A scored call has one column per speaker, keyed "commentator|doc_id" (the ledger's column key).
A call with no scores yet has ONE column, keyed "*|doc_id", because who speaks in it is only known
once it is scored; it becomes one column per speaker then.

THE HIDDEN SET
--------------
The browser store `persp-hidden` ({"cols": [...], "subs": [...]}, in app/main.py so both pages
share it) lists what is HIDDEN, so a new call shows by default. A "*|doc_id" entry hides the whole
call, including speakers who only appear once it is scored: a call unticked today does not come
back tomorrow because a scoring job ran.

assets/table_ticks.js applies the same two rules in the browser for the Calls page's tick boxes;
change them together.
"""

from __future__ import annotations

ANY = "*"

# The table's opening view: every call, newest first, up to 500 columns (user, 2026-12-24).
DEFAULT_VIEW = {"show": "all", "order": "new", "limit": 500}
LIMITS = (100, 250, 500)


def call_key(doc_id: str) -> str:
    """The key that stands for a whole call."""
    return f"{ANY}|{doc_id}"


def is_hidden(key: str, gone: set[str]) -> bool:
    """True when a column is hidden itself or its whole call is."""
    return key in gone or call_key(key.split("|", 1)[1]) in gone


def set_shown(keys: list[str], shown: bool, gone: set[str], all_keys: list[str]) -> set[str]:
    # ============================================================================
    # THE HIDDEN SET after showing or hiding `keys`. Whole-call entries are first
    # spelled out as the call's own columns, so showing one speaker of a hidden call
    # leaves the others hidden. A call that ends up fully hidden is stored as its
    # "*" entry again. Keys that no longer exist drop out.
    # ============================================================================
    hidden = {k for k in all_keys if is_hidden(k, gone)}
    hidden = hidden - set(keys) if shown else hidden | set(keys)
    by_doc: dict[str, list[str]] = {}
    for k in all_keys:
        by_doc.setdefault(k.split("|", 1)[1], []).append(k)
    for doc, ks in by_doc.items():
        if all(k in hidden for k in ks):
            hidden = (hidden - set(ks)) | {call_key(doc)}
    return hidden


def as_view(stored) -> dict:
    """The stored view with anything missing or unknown replaced by the default."""
    v = {**DEFAULT_VIEW, **(stored or {})}
    if v["show"] not in ("all", "scored", "unscored"):
        v["show"] = DEFAULT_VIEW["show"]
    if v["order"] not in ("new", "old"):
        v["order"] = DEFAULT_VIEW["order"]
    if v["limit"] not in LIMITS:
        v["limit"] = DEFAULT_VIEW["limit"]
    return v


def newest(columns: list[dict], limit: int) -> list[dict]:
    """The `limit` most recent columns, in the order they were given."""
    if len(columns) <= limit:
        return columns
    keep = {c["key"] for c in sorted(columns, key=lambda c: c["date"], reverse=True)[:limit]}
    return [c for c in columns if c["key"] in keep]
