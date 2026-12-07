"""
SITE PATHS — where the published write-ups live, named ONCE (13-04, 2026-12-06).

The put-hedging write-ups moved from ``research/validation/`` to ``research/put_option_hedging/``
on 2026-12-06. Every pipeline that builds a page reads its Markdown from that folder, and before
the move three of them spelled the folder out themselves. They now import it from here, so a
future rename is a one-line change and every page still rebuilds without hunting for the path.

The published URLs under ``docs/`` (``docs/probing``, ``docs/validation``, ``docs/optimisation``)
are deliberately NOT tied to this name: a rename of the source folder must not move a public URL.
"""

from pathlib import Path

# Repo root: src/pipelines/site_paths.py -> parents[2].
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# The folder holding the put-hedging write-ups (Markdown) and their cell scripts.
RESEARCH_WRITEUPS = PROJECT_ROOT / "research" / "put_option_hedging"
