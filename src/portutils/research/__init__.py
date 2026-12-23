"""Research layer — commentary passages and the source × theme score ledger.

Pure by design (src/CLAUDE.md): functions take text or rows and return data. Reading transcripts
and writing the ledger happen in src/pipelines/ and app/console_data.py.
"""

from .passages import Passage, split_passages, doc_id_for
from .scores import ScoreRow, latest_scores, score_colour, theme_rollup

__all__ = [
    "Passage", "split_passages", "doc_id_for",
    "ScoreRow", "latest_scores", "score_colour", "theme_rollup",
]
