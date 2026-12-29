"""The source × theme score ledger: rows, supersession, roll-ups and colours.

THE LEDGER
----------
data/processed/theme_scores/scores.jsonl, one JSON object per line, append-only. Each row is one
commentator's view on one sub-theme in one document. Editing a score appends a new row with the
same cell key; the newest row wins and the older ones stay as history.

A "column" on the perspectives page is one commentator in one document: different speakers are
different opinions even when they work for the same house (user, 2026-12-14), so columns are
never merged by firm.

Pure: no file access. app/console_data.py reads and writes the file.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone


@dataclass
class ScoreRow:
    """One judgement: a commentator's stance on a sub-theme, in one document."""
    commentator: str            # "Mike Wilson"
    house: str                  # "Morgan Stanley"
    doc_id: str                 # path under data/raw/commentary/ without ".md"
    doc_date: str               # ISO date the document belongs to
    doc_title: str
    source_label: str           # "MS Thoughts on the Market", "Bloomberg Surveillance", ...
    theme_id: str               # config/research_themes.yaml theme id
    sub_theme_id: str           # its sub-theme id
    score: int                  # -100 .. +100, positive = favourable to holding the exposure
    horizon: str                # "<=3m" | "3-12m" | "1-3y" | "structural"
    confidence: str             # extraction confidence: "low" | "medium" | "high"
    summary: str                # the view in the scorer's own words (safe to publish)
    passage_ids: list[str] = field(default_factory=list)   # supporting passages
    best_passage_id: str = ""   # the one shown on hover
    # passage_id -> [start, end] character offsets of the quoted words inside that passage.
    # Numbers only: the public ledger points at the exact sentence without carrying its text.
    quote_spans: dict[str, list[int]] = field(default_factory=dict)
    # Numbers the speaker actually stated, when they gave any: {"low", "mid", "high", "unit"},
    # each bound optional. e.g. Rieder "equities 10 to 15 next year" -> low 10, high 15,
    # unit "% 12m return". The page's Bear / Base / Bull columns show these beside the scores.
    outcome: dict = field(default_factory=dict)
    # "proposed" (a model's or an unreviewed score) | "accepted" | "edited" | "rejected".
    # Approving a score on the page flips proposed -> accepted; "edited" (sources changed by hand)
    # also counts as approved.
    status: str = "accepted"
    flagged: bool = False       # raised from the sidebar's flag: "come back to this one"
    author: str = "user"        # "user" | "model"
    # The Claude model id that proposed the answer; kept when the user approves or edits it. Empty for
    # rows written before 2026-12-25 and for answers no model proposed.
    model: str = ""
    created: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))

    @property
    def column_key(self) -> str:
        """One commentator in one document — the page's column."""
        return f"{self.commentator}|{self.doc_id}"

    @property
    def cell_key(self) -> str:
        """Column plus sub-theme — the unit that supersession works on."""
        return f"{self.column_key}|{self.sub_theme_id}"

    def to_json(self) -> dict:
        return asdict(self)

    @classmethod
    def from_json(cls, d: dict) -> "ScoreRow":
        # Ignore unknown keys so an older reader never chokes on a newer ledger.
        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        return cls(**known)


def latest_scores(rows: list[ScoreRow]) -> dict[str, ScoreRow]:
    # ============================================================================
    # SUPERSESSION: newest row per cell wins; a "rejected" latest row removes the cell.
    # Rows are compared by `created` timestamp, so the ledger's line order does not matter.
    # ============================================================================
    best: dict[str, ScoreRow] = {}
    for r in rows:
        cur = best.get(r.cell_key)
        if cur is None or r.created >= cur.created:
            best[r.cell_key] = r
    return {k: v for k, v in best.items() if v.status != "rejected"}


def is_approved(row: "ScoreRow") -> bool:
    """Accepted or hand-edited scores count as approved; proposed ones do not."""
    return row.status in ("accepted", "edited")


def theme_rollup(cells: dict[str, ScoreRow], column_key: str, sub_theme_ids: list[str]) -> float | None:
    """A commentator's theme-level score: the mean of their scored sub-themes, or None.

    Unscored sub-themes are left out rather than counted as zero: silence on a sub-theme is not
    a neutral view.
    """
    vals = [cells[f"{column_key}|{s}"].score for s in sub_theme_ids if f"{column_key}|{s}" in cells]
    return sum(vals) / len(vals) if vals else None


# Colour ramp, user spec 2026-12-14: dark red through white, then light to deep green.
# Anchors are (score, hex); colours in between are linearly interpolated in RGB.
_RAMP = [
    (-100, "#7f1d1d"),   # dark red
    (-50, "#e8837a"),    # light red
    (0, "#ffffff"),      # white
    (50, "#9ed4a4"),     # light green
    (100, "#14532d"),    # deep green
]


def _hex_to_rgb(h: str) -> tuple[int, int, int]:
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def score_colour(score: float) -> tuple[str, str]:
    """(background, text colour) for a score. Text turns white on the dark ends."""
    s = max(-100.0, min(100.0, float(score)))
    for (s0, c0), (s1, c1) in zip(_RAMP, _RAMP[1:]):
        if s0 <= s <= s1:
            t = (s - s0) / (s1 - s0)
            a, b = _hex_to_rgb(c0), _hex_to_rgb(c1)
            rgb = tuple(round(x + (y - x) * t) for x, y in zip(a, b))
            bg = "#%02x%02x%02x" % rgb
            # Relative luminance decides the ink: dark backgrounds get white text.
            lum = (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) / 255
            return bg, ("#ffffff" if lum < 0.55 else "#1f2328")
    return "#ffffff", "#1f2328"
