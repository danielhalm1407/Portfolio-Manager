"""Scoring jobs started from the console: scope, status and command lines (PAUL plan 17-10).

Pure helpers only. The process that does the work is src/pipelines/regenerate_job.py; the console
(app/pages/themes.py, app/pages/add_calls.py) writes a job SPEC, starts that process, and polls the
STATUS file it writes. Everything here can be unit-tested without Claude, a network or a ledger.

A job is one of two kinds:
  add-calls    pull new episodes for the ticked sources, build passages, then (optionally) score
               the new calls.
  regenerate   re-score existing calls, narrowed to a SCOPE: which calls, which speakers in them,
               which questions, and optionally which passages may be used as evidence.

A SCOPE is always explicit lists, never "everything" implied by an empty field, except where noted:
the page resolves "this row for every visible column" into concrete doc ids, commentators and
sub-theme ids before the job starts, so the runner never needs to know what the page was showing.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone

# A running job writes a heartbeat at least this often (regenerate_job.py ticks every few seconds
# while it waits on a child process). A "running" status older than this is treated as dead —
# the process was killed, or the laptop slept — so a new job may start.
STALE_AFTER = timedelta(minutes=10)

# The steps a job walks through, in order; the page shows them as a progress line.
STEPS = ["ingest", "passages", "packs", "score", "check", "synthesise", "apply", "done"]


@dataclass
class JobSpec:
    # ============================================================================
    # WHAT THE CONSOLE ASKS FOR. Written to data/processed/jobs/<id>.spec.json by
    # the page and read once by the runner. Every list is explicit (see module doc).
    # ============================================================================
    job_id: str
    kind: str                                   # "add-calls" | "regenerate"
    label: str = ""                             # what the page shows: "Refresh: Fed path · all columns"
    sources: list[str] = field(default_factory=list)       # add-calls: source keys from sources.yaml
    score: bool = True                          # add-calls: score the new calls after pulling
    docs: list[str] = field(default_factory=list)          # regenerate: calls to re-score
    commentators: list[str] = field(default_factory=list)  # regenerate: speakers in scope; [] = all in those calls
    # regenerate: exact grid columns ("commentator|doc_id") in scope; [] = no column limit. Finer than
    # docs x commentators: a row refresh over two calls must not score speaker A in the call where
    # only speaker B's column is shown.
    columns: list[str] = field(default_factory=list)
    sub_themes: list[str] = field(default_factory=list)    # regenerate: questions in scope; [] = all
    passages: list[str] = field(default_factory=list)      # regenerate: evidence limited to these ids; [] = any
    replace_approved: bool = False              # a user-started regenerate may supersede an approved answer
    # add-calls: pull only these episodes, {source key: [feed GUID, ...]}; {} = each source's own rule.
    episodes: dict[str, list[str]] = field(default_factory=dict)
    # The Claude model id every agent in the job uses; "" = the default in config/settings.yaml.
    model: str = ""

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=1)

    @classmethod
    def from_json(cls, text: str) -> "JobSpec":
        raw = json.loads(text)
        # Ignore unknown keys so an older runner can read a newer spec without crashing.
        return cls(**{k: v for k, v in raw.items() if k in cls.__dataclass_fields__})


# Measured on the 25-call job of 2026-12-24 (3 Claude runs at once): 487 s to score 25 calls and
# 263 s to write 29 syntheses. Wall-clock seconds per item, so already divided by the parallelism.
SECONDS_PER_CALL = 19.5
SECONDS_PER_SYNTHESIS = 9
# Agents at once, the parallelism those two figures already include (regenerate_job.MAX_PARALLEL).
PARALLEL = 3
# New tokens (input plus output, re-read input left out) per agent. A call: six runs with the shorter
# packs on 2026-12-25 averaged 51,000, near-equal on Opus and Sonnet. A synthesis: 39 runs on
# 2026-12-25 used about 0.8 million.
TOKENS_PER_CALL = 50_000
TOKENS_PER_SYNTHESIS = 20_000
# A job writes each changed question's synthesis once, at the end; about this many ever change.
_MAX_QUESTIONS = 35


def _questions(n_calls: int, in_scope: int = 0) -> int:
    # Questions a job is likely to change: a call answers about five questions, and a targeted
    # refresh can never change more than it has in scope (0 = every question).
    return min(_MAX_QUESTIONS, 5 * n_calls, in_scope or _MAX_QUESTIONS)


def estimate_minutes(n_calls: int, in_scope: int = 0) -> int:
    """Rough whole minutes to score `n_calls`, syntheses included; at least 1."""
    # Agents run in rounds of PARALLEL, so one call takes as long as three.
    def rounds(n: int) -> int:
        return -(-n // PARALLEL) * PARALLEL
    return max(1, round((rounds(n_calls) * SECONDS_PER_CALL
                         + rounds(_questions(n_calls, in_scope)) * SECONDS_PER_SYNTHESIS) / 60))


def estimate_tokens(n_calls: int, in_scope: int = 0) -> int:
    """Rough new tokens to score `n_calls`, syntheses included."""
    return n_calls * TOKENS_PER_CALL + _questions(n_calls, in_scope) * TOKENS_PER_SYNTHESIS


def batches(docs: list[str], size: int = 25) -> list[list[str]]:
    """`docs` in groups of `size`: a long job saves its scores after each group."""
    return [docs[i:i + size] for i in range(0, len(docs), size)]


def new_job_id(now: datetime | None = None) -> str:
    """'job-20261218-213005': sortable, unique per second, safe as a file and batch name."""
    now = now or datetime.now(timezone.utc)
    return now.strftime("job-%Y%m%d-%H%M%S")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_status(spec: JobSpec) -> dict:
    # ============================================================================
    # THE STATUS FILE'S SHAPE. The runner updates it in place; the page reads it.
    # `log` holds short lines (counts, ids, errors), never transcript or quote text:
    # status files are gitignored anyway, but the page shows them and the rule is
    # simpler kept everywhere.
    # ============================================================================
    return {"job_id": spec.job_id, "kind": spec.kind, "label": spec.label, "state": "running",
            "step": STEPS[0], "started": now_iso(), "heartbeat": now_iso(), "finished": "",
            "counts": {}, "log": [], "error": ""}


def is_live(status: dict | None, now: datetime | None = None) -> bool:
    """True while a job is running and its heartbeat is recent (see STALE_AFTER)."""
    if not status or status.get("state") != "running":
        return False
    try:
        beat = datetime.fromisoformat(status["heartbeat"])
    except (KeyError, ValueError):
        return False
    return (now or datetime.now(timezone.utc)) - beat < STALE_AFTER


def progress_text(status: dict | None) -> str:
    """One line for the toolbar chip: 'Scoring 2/3 calls…', 'Done: 12 proposed', 'Failed: …'."""
    if not status:
        return ""
    c = status.get("counts", {})
    if status.get("state") == "failed":
        return f"Failed: {status.get('error', '')[:80]}"
    if status.get("state") == "done":
        bits = []
        if "new_calls" in c:
            bits.append(f"{c['new_calls']} new call{'s' * (c['new_calls'] != 1)}")
        if "appended" in c:
            bits.append(f"{c['appended']} proposed")
        return "Done: " + (", ".join(bits) or "nothing new")
    words = {"ingest": "Pulling episodes", "passages": "Splitting passages", "packs": "Building packs",
             "score": "Scoring", "check": "Checking", "synthesise": "Writing syntheses", "apply": "Saving"}
    step = status.get("step", "")
    extra = f" {c.get('scored', 0)}/{c.get('packs', 0)} calls" if step == "score" and c.get("packs") else ""
    return f"{words.get(step, step)}{extra}…"


def scope_note(spec: JobSpec, sub_names: dict[str, str] | None = None) -> str:
    # ============================================================================
    # THE "SCOPE OF THIS RUN" SECTION a scoped call pack carries. The call-scorer
    # reads its pack and the rubric only, so the restriction has to be written into
    # the pack itself. Code still filters the output afterwards (filter_payload):
    # the note keeps the scorer from wasting effort, the filter is the guarantee.
    # Empty for an unscoped run, so a normal pack is unchanged.
    # ============================================================================
    sub_names = sub_names or {}
    lines = []
    if spec.commentators:
        lines.append("- Score ONLY these speakers: " + ", ".join(spec.commentators) + ".")
    if spec.sub_themes:
        lines.append("- Answer ONLY these questions: "
                     + "; ".join(f"`{s}` {sub_names.get(s, '')}".strip() for s in spec.sub_themes) + ".")
    if spec.passages:
        short = [p.split("#")[-1] for p in spec.passages]
        lines.append("- Use ONLY these passages as evidence (quotes from any other passage will be dropped): "
                     + ", ".join(short) + ".")
    if not lines:
        return ""
    return "\n".join(["## Scope of this run (the user asked for a re-score)", "",
                      "This is a targeted re-score. Every other answer in the call stays as it is.", ""]
                     + lines + [""])


def filter_payload(payload: dict, spec: JobSpec) -> tuple[dict, int]:
    # ============================================================================
    # KEEP ONLY IN-SCOPE PROPOSALS from one scorer's JSON. Returns (payload, dropped).
    #   commentators  match on the name the scorer gave (case- and space-insensitive),
    #                 the same string the ledger keys its columns by
    #   sub_themes    exact sub-theme ids
    #   passages      every quoted passage id must be in the allowed set
    # An unscoped spec returns the payload unchanged.
    # ============================================================================
    def norm(s: str) -> str:
        return " ".join(str(s).lower().split())

    who = {norm(c) for c in spec.commentators}
    # Columns compare as (speaker, call) pairs; the call is the payload's own doc_id.
    cols = {(norm(c.split("|", 1)[0]), c.split("|", 1)[1]) for c in spec.columns if "|" in c}
    doc = payload.get("doc_id", "")
    subs = set(spec.sub_themes)
    allowed = set(spec.passages)
    kept, dropped = [], 0
    for p in payload.get("proposals", []):
        if who and norm(p.get("commentator", "")) not in who:
            dropped += 1
            continue
        if cols and (norm(p.get("commentator", "")), doc) not in cols:
            dropped += 1
            continue
        if subs and p.get("sub_theme_id") not in subs:
            dropped += 1
            continue
        if allowed:
            pids = {q.get("passage_id") for q in p.get("quotes", []) if isinstance(q, dict)}
            if not pids or not pids <= allowed:
                dropped += 1
                continue
        kept.append(p)
    return {**payload, "proposals": kept}, dropped


def claude_command(agent: str, task: str, claude: str = "claude", model: str = "") -> list[str]:
    # ============================================================================
    # ONE HEADLESS CLAUDE CODE RUN for a subagent definition in .claude/agents/.
    #   -p                      print mode: run the task and exit, no interactive UI
    #   --agent                 the session takes that agent's instructions and tools
    #   --allowedTools          Read and Write only, as the agent files declare; nothing
    #                           else runs without a prompt, and there is no one to answer one
    #   --permission-mode       acceptEdits so the Write of the output JSON goes through
    #   --output-format text    the short reply is logged; the real output is the file
    #   --model                 the job's model; left out when empty, which is Claude Code's default
    # Runs on the machine's own Claude Code login (no API key), as 17-10 specifies.
    # ============================================================================
    return [claude, "-p", task, "--agent", agent, "--allowedTools", "Read", "Write",
            "--permission-mode", "acceptEdits", "--output-format", "text"] + (["--model", model] if model else [])
