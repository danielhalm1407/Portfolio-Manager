"""Calls tracker helpers: guests from show notes, and who "Speaker 3" is.

Pure: takes text and rows, returns data. app/console_data.py does the reading.

WHY THIS EXISTS
---------------
The calls tracker lists every speaker in every episode with a role and a company, and the
transcript view should say "Rick Rieder", not "Speaker 3". Two sources give that:

  * show notes: Bloomberg lists guests as "Name, Role at Company" (sometimes "1) Name, Role at
    Company, discusses ..."), so guests of unscored episodes still get a row;
  * the score ledger: every scored quote sits in a passage whose label is "Speaker N", and the
    score names the commentator, so the label can be mapped back to a name.
"""

from __future__ import annotations

import re
from collections import Counter

# Verbs that end the role/company clause in a numbered show-notes line:
# "1) Brian Belski, CEO at Humilis Investments, brings us into the market open ..."
_TOPIC_START = re.compile(r",?\s+(?:on|discuss(?:es)?|talks?|brings?|joins?|says|explains|preview(?:s)?|with)\b", re.I)


def parse_guests(show_notes: str) -> list[dict]:
    # ============================================================================
    # SHOW NOTES -> [{name, role, company}], in the order listed.
    # Reads only the lines after "Featuring:". Lines that do not look like
    # "Name, description" are skipped rather than guessed at.
    # ============================================================================
    idx = show_notes.find("Featuring:")
    if idx < 0:
        return []
    guests = []
    for line in show_notes[idx + len("Featuring:"):].splitlines():
        line = line.strip()
        # Stop at the footer ("See omnystudio.com/listener ...").
        if not line or line.lower().startswith("see omny"):
            continue
        line = re.sub(r"^\d+\)\s*", "", line)            # "1) " numbering
        if ", " not in line:
            continue
        name, rest = line.split(", ", 1)
        # A name is two to four capitalised words; anything else is prose, not a guest line.
        if not re.fullmatch(r"(?:[A-Z][\w.'’-]*\s){1,3}[A-Z][\w.'’-]*", name.strip()):
            continue
        # Drop the topic clause, then split "Role at Company" on its last " at ".
        rest = _TOPIC_START.split(rest, maxsplit=1)[0].strip().rstrip(",")
        role, company = (rest.rsplit(" at ", 1) + [""])[:2] if " at " in rest else (rest, "")
        guests.append({"name": name.strip(), "role": role.strip(), "company": company.strip()})
    return guests


def speaker_names(score_rows, passage_speakers: dict[str, str]) -> dict[str, str]:
    # ============================================================================
    # TRANSCRIPT LABEL -> COMMENTATOR, for one document.
    # `passage_speakers` maps passage_id -> its label ("Speaker 3"). Each scored quote
    # votes for (label -> commentator); the most-voted name wins, so one mis-split
    # passage cannot rename a speaker. Labels that are already names map to themselves.
    # ============================================================================
    votes: dict[str, Counter] = {}
    for r in score_rows:
        for pid in r.passage_ids:
            label = passage_speakers.get(pid, "")
            if label.startswith("Speaker "):
                votes.setdefault(label, Counter())[r.commentator] += 1
    return {label: c.most_common(1)[0][0] for label, c in votes.items()}


def same_person(a: str, b: str) -> bool:
    """Loose name match for de-duplicating show-notes guests against scored commentators.

    Compares surnames, because show notes and introductions disagree on first names
    ("Bob" / "Robert" Hormats) far more often than on surnames.
    """
    sa, sb = a.strip().split()[-1].lower(), b.strip().split()[-1].lower()
    return sa == sb
