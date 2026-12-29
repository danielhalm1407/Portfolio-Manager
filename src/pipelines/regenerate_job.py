"""Run one scoring job the console started: add calls, or regenerate a scope (PAUL plan 17-10).

    python src/pipelines/regenerate_job.py --spec data/processed/jobs/<job id>.spec.json

The console writes the spec (portutils.research.jobs.JobSpec), starts this script as a detached
background process, and polls data/processed/jobs/<job id>.json for progress. It can also be run
by hand with a spec file, which is how it is debugged.

STEPS (each one updates the status file, so the page's progress line follows along)
-----
  ingest      add-calls only: ingest_podcasts.py --source S for each ticked source
  passages    add-calls only: build_passages.py, so new calls get numbered passages
  packs       one context pack per call (scoring_context.build_pack), with a "Scope of this run"
              section for a targeted regenerate
  score       one headless `claude -p --agent call-scorer` per pack, up to MAX_PARALLEL at once;
              each writes its proposals JSON; out-of-scope proposals are then dropped in code
  check       apply_proposals.check_batch: schema, known question, verified quotes, approved gate
  synthesise  one question pack per changed question, one `claude -p --agent question-synthesist`
              per pack (same parallel cap)
  apply       apply_proposals.py --batch B --apply --syntheses --model M [--replace-approved]

THE MODEL is the spec's, or the default in config/settings.yaml (`scoring:`). Scorers and synthesists
both use it, and every row the job appends records it.

LONG JOBS (more than BATCH calls, 2026-12-24) score and apply in batches named <job id>-b01, -b02 and so
on, and write the syntheses once at the end under the job's own name. A crash, a sleeping laptop or a
usage limit then loses at most one batch, and starting again skips the calls already scored.

THREADING / PROCESS MODEL
-------------------------
One process per job. Child processes (the pipelines and each `claude -p`) run with subprocess; a
small thread pool runs up to MAX_PARALLEL Claude children at once. A heartbeat thread rewrites the
status file every HEARTBEAT seconds, so a page can tell a slow job from a dead one
(jobs.STALE_AFTER). Only one job runs at a time: the console refuses to start another while
jobs.is_live() says the last one is running.

What never happens here: no transcript or quote text goes into the status file (counts, ids and
short errors only), and nothing is rewritten in the ledger (apply_proposals appends).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIPELINES = ROOT / "src" / "pipelines"
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(PIPELINES))

from portutils.research import jobs                                # noqa: E402
from portutils.utils import config                                 # noqa: E402

JOBS_DIR = ROOT / "data" / "processed" / "jobs"
RAW = ROOT / "data" / "raw" / "commentary"
PACKS = ROOT / "data" / "processed" / "commentary" / "packs"
PROPOSALS = ROOT / "data" / "processed" / "commentary" / "proposals"
# The scorer's output format, named in every scorer task (see score_one).
SCHEMA = ".claude/skills/score-commentary/proposal.schema.json"

# Three Claude runs at once, as the handoff suggested: enough to finish a few calls quickly, few
# enough not to hit the subscription's rate limits or starve the laptop while Whisper runs.
MAX_PARALLEL = 3
# Calls per batch in a long job (see LONG JOBS above).
BATCH = 25
# Seconds between heartbeats; well inside jobs.STALE_AFTER.
HEARTBEAT = 5
# A single scorer on a long transcript can take several minutes; beyond this it is stuck.
CLAUDE_TIMEOUT = 20 * 60


class Job:
    # ============================================================================
    # ONE JOB'S STATUS FILE, written atomically (temp file + replace) so the page
    # never reads half a JSON document. A lock guards the in-memory dict because
    # the heartbeat thread and the worker threads all write it.
    # ============================================================================
    def __init__(self, spec: jobs.JobSpec):
        self.spec = spec
        self.path = JOBS_DIR / f"{spec.job_id}.json"
        self.status = jobs.new_status(spec)
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self.write()

    def write(self) -> None:
        with self._lock:
            self.status["heartbeat"] = jobs.now_iso()
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.status, indent=1), encoding="utf-8")
            # Windows refuses the swap (WinError 5) while another process has the target open:
            # the console reading it, or OneDrive syncing the repo folder. That killed the first
            # 4-show job on 2026-12-18 after an hour of transcription. Retry briefly, and if the
            # file stays locked skip this one write: the next heartbeat writes the same state again,
            # so a missed status write must never fail the job itself.
            for attempt in range(10):
                try:
                    os.replace(tmp, self.path)
                    return
                except PermissionError:
                    time.sleep(0.2 * (attempt + 1))

    def step(self, name: str) -> None:
        self.status["step"] = name
        self.log(f"— {name}")

    def log(self, line: str) -> None:
        # Short lines only; the page shows the last few. Printed too, for a run by hand.
        print(line, flush=True)
        with self._lock:
            self.status["log"] = (self.status["log"] + [line])[-60:]
        self.write()

    def count(self, key: str, value: int) -> None:
        with self._lock:
            self.status["counts"][key] = value
        self.write()

    def heartbeat_forever(self) -> None:
        # Runs on a daemon thread for the life of the job.
        while not self._stop.wait(HEARTBEAT):
            self.write()

    def finish(self, state: str, error: str = "") -> None:
        self._stop.set()
        self.status.update(state=state, error=error, finished=jobs.now_iso(),
                           step="done" if state == "done" else self.status["step"])
        self.write()


def _env() -> dict:
    # ============================================================================
    # CHILD PROCESS ENVIRONMENT. ffmpeg (for Whisper) is installed in the conda env's
    # Library/bin, which is on PATH in an activated shell but NOT when the console was
    # started from a Start-menu shortcut. Prepending it here makes the ingest step work
    # however the console was launched. UTF-8 output so log lines decode on Windows.
    # ============================================================================
    env = dict(os.environ)
    extra = [str(Path(sys.executable).parent / "Library" / "bin"), str(Path(sys.executable).parent / "Scripts")]
    env["PATH"] = os.pathsep.join(extra + [env.get("PATH", "")])
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _run_py(job: Job, script: str, *args: str) -> str:
    # Run one of the repo's pipelines with THIS Python; raise with its last lines on failure.
    cmd = [sys.executable, str(PIPELINES / script), *args]
    p = subprocess.run(cmd, cwd=ROOT, env=_env(), capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    if p.returncode != 0:
        tail = (p.stderr or p.stdout).strip().splitlines()[-3:]
        raise RuntimeError(f"{script} failed: " + " | ".join(tail))
    return p.stdout


def _claude(job: Job, agent: str, task: str, out: Path, label: str) -> bool:
    # ============================================================================
    # ONE HEADLESS CLAUDE CODE RUN. Success means the agent wrote its output file;
    # its text reply is only logged (one line). A failure is logged and returns
    # False: one bad call must not sink the rest of the batch.
    # ============================================================================
    claude = shutil.which("claude")
    if not claude:
        job.log(f"  {label}: Claude Code not found on PATH")
        return False
    try:
        p = subprocess.run(jobs.claude_command(agent, task, claude, job.spec.model), cwd=ROOT, env=_env(),
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=CLAUDE_TIMEOUT)
    except subprocess.TimeoutExpired:
        job.log(f"  {label}: timed out after {CLAUDE_TIMEOUT // 60} min")
        return False
    if not out.exists():
        reason = (p.stderr or p.stdout or "").strip().splitlines()[-1:] or ["no output file"]
        job.log(f"  {label}: no output ({reason[0][:120]})")
        return False
    job.log(f"  {label}: ok")
    return True


def _raw_files() -> set[str]:
    return {p.as_posix() for p in RAW.rglob("*.md")} if RAW.exists() else set()


def run(spec: jobs.JobSpec) -> None:
    # Settle the model once, so the agents and the ledger rows cannot disagree about it.
    spec.model = spec.model or config.default_scoring_model()
    job = Job(spec)
    threading.Thread(target=job.heartbeat_forever, daemon=True).start()
    try:
        _run_steps(job, spec)
        job.finish("done")
    except Exception as exc:  # noqa: BLE001 — every failure lands in the status file
        job.log(f"failed: {exc}")
        job.finish("failed", str(exc)[:300])


def _run_steps(job: Job, spec: jobs.JobSpec) -> None:
    import console_data as data

    batch = spec.job_id
    docs = list(spec.docs)
    if spec.model and spec.score:
        job.log(f"  model {spec.model}")

    # Step 1 (add-calls): pull each ticked source. New calls are the raw files that appear.
    if spec.kind == "add-calls":
        job.step("ingest")
        before = _raw_files()
        for src in spec.sources:
            job.log(f"  pulling {src}")
            # Episodes picked one by one on the Add calls page; none = the source's own rule.
            picked = [a for g in spec.episodes.get(src, []) for a in ("--guid", g)]
            out = _run_py(job, "ingest_podcasts.py", "--source", src, *picked)
            # Keep the ingest's own one-line verdicts (wrote / skip / FAILED); no transcript text.
            for line in out.splitlines():
                if line.strip().startswith(("wrote", "FAILED")):
                    job.log("    " + line.strip()[:140])
        new_files = sorted(_raw_files() - before)
        job.count("new_calls", len(new_files))
        if not new_files:
            job.log("  no new episodes")
            return
        # Step 2: passages for every document (the script rebuilds all; deterministic ids).
        job.step("passages")
        _run_py(job, "build_passages.py")
        docs = [Path(f).relative_to(RAW).with_suffix("").as_posix() for f in new_files]
        if not spec.score:
            job.log("  scoring skipped (unticked)")
            return

    # A call without passages cannot be scored: its transcript is not on this machine (e.g. a call
    # scored in a cloud session). Say which, rather than fail inside a scorer.
    missing = [d for d in docs if not data.load_passages(d)]
    if missing:
        job.log(f"  {len(missing)} call(s) have no transcript on this machine; pull them with Add calls first")
        docs = [d for d in docs if d not in missing]
    if not docs:
        raise RuntimeError("no call in scope has a transcript on this machine")

    # A long job: score and apply batch by batch, then one round of syntheses for everything. The
    # last call applies no scores (its folder holds syntheses only), so nothing is appended twice.
    groups = jobs.batches(docs, BATCH)
    if len(groups) > 1:
        rows = []
        for i, group in enumerate(groups, 1):
            job.log(f"  batch {i} of {len(groups)}")
            rows += _score_docs(job, spec, f"{spec.job_id}-b{i:02d}", group, len(docs), (i - 1) * BATCH)
        _synthesise_and_apply(job, spec, batch, rows)
        return
    rows = _score_docs(job, spec, batch, docs, len(docs), 0, apply=False)
    if rows:
        _synthesise_and_apply(job, spec, batch, rows)


def _score_docs(job: Job, spec: jobs.JobSpec, batch: str, docs: list[str], total: int, before: int,
                apply: bool = True) -> list:
    # ============================================================================
    # STEPS 3-5 FOR ONE BATCH: packs, scoring, checks; with `apply`, its rows go to
    # the ledger at once. Returns the rows that passed. `total` and `before` are the
    # whole job's call count and the calls done in earlier batches, for the chip.
    # ============================================================================
    import console_data as data
    import scoring_context
    from apply_proposals import check_batch
    from portutils.utils import config

    # Step 3: packs, with the scope note for a targeted regenerate.
    job.step("packs")
    sub_names = {s["id"]: s["name"] for t in config.RESEARCH_THEMES for s in t["sub_themes"]}
    note = jobs.scope_note(spec, sub_names)
    pack_dir, prop_dir = PACKS / batch, PROPOSALS / batch
    pack_dir.mkdir(parents=True, exist_ok=True)
    prop_dir.mkdir(parents=True, exist_ok=True)
    packs = []
    for d in docs:
        path = pack_dir / f"{scoring_context.slug(d)}.md"
        path.write_text(scoring_context.build_pack(d, scope=note), encoding="utf-8")
        packs.append(path)
    job.count("packs", total)

    # Step 4: score each pack with the call-scorer agent, MAX_PARALLEL at a time.
    job.step("score")
    done = {"n": 0}

    def score_one(pack: Path) -> None:
        out = prop_dir / f"{pack.stem}.json"
        # The schema is named explicitly: the agent file says "the format of proposal.schema.json"
        # but tells the agent to read only the rubric and the pack, and the first headless run
        # (2026-12-18) invented its own keys ("person", "affiliation") that the checker rejects.
        task = (f"Context pack: {pack.relative_to(ROOT).as_posix()}\n"
                f"Output path: {out.relative_to(ROOT).as_posix()}\n"
                f"Schema: {SCHEMA} (read it too; use exactly its keys: doc_id, speaker_names, proposals; "
                "each proposal has commentator, house, sub_theme_id, score, horizon, confidence, summary, "
                "quotes [{passage_id, text}], best_passage_id, and optional outcome, peer_note)\n"
                "Score this call as your instructions say.")
        _claude(job, "call-scorer", task, out, pack.stem[:60])
        done["n"] += 1
        job.count("scored", before + done["n"])

    with ThreadPoolExecutor(MAX_PARALLEL) as pool:
        list(pool.map(score_one, packs))
    # Not one output from several scorers means Claude itself is unavailable (a usage limit, a lost
    # login), so stop here rather than fail through every remaining batch.
    if len(packs) >= 3 and not any(prop_dir.glob("*.json")):
        raise RuntimeError("no scorer wrote any output; Claude may have hit a usage limit")

    # Drop out-of-scope proposals in code; the unfiltered output is kept beside it for debugging
    # under a suffix the checker does not read.
    dropped = 0
    for f in prop_dir.glob("*.json"):
        try:
            payload = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        kept, n = jobs.filter_payload(payload, spec)
        if n:
            f.with_suffix(".json.unfiltered").write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
            f.write_text(json.dumps(kept, indent=1, ensure_ascii=False), encoding="utf-8")
            dropped += n
    if dropped:
        job.log(f"  dropped {dropped} out-of-scope proposal(s)")

    # Step 5: the code checks, as a dry run, to know which questions changed.
    job.step("check")
    results, _ = check_batch(batch, replace_approved=spec.replace_approved)
    ok_rows = [c.row for c in results if c.row]
    counts = job.status["counts"]
    job.count("passed", counts.get("passed", 0) + len(ok_rows))
    job.count("rejected", counts.get("rejected", 0) + len(results) - len(ok_rows))
    if not ok_rows:
        # A real outcome, not a failure: the speaker or article may take no view on the questions.
        job.log("  no view found")
        job.count("appended", counts.get("appended", 0))
        return []
    if apply:
        _apply(job, spec, batch)
    return ok_rows


def _apply(job: Job, spec: jobs.JobSpec, batch: str, *extra: str) -> None:
    # Append one batch through the same script a person would run.
    job.step("apply")
    args = ["--batch", batch, "--apply", *extra] + (["--replace-approved"] if spec.replace_approved else [])
    args += ["--model", spec.model] if spec.model else []
    out = _run_py(job, "apply_proposals.py", *args)
    n = next((int(l.split()[1]) for l in out.splitlines() if l.startswith("appended") and "proposed" in l), 0)
    job.count("appended", job.status["counts"].get("appended", 0) + n)
    job.log(f"  appended {n} proposed answer(s)")


def _synthesise_and_apply(job: Job, spec: jobs.JobSpec, batch: str, ok_rows: list) -> None:
    # ============================================================================
    # STEPS 6-7: one synthesis per question that `ok_rows` touched, then append.
    # ============================================================================
    import scoring_context
    pack_dir, prop_dir = PACKS / batch, PROPOSALS / batch

    # Step 6: one synthesis per changed question.
    job.step("synthesise")
    q_dir = pack_dir / "questions"
    q_dir.mkdir(parents=True, exist_ok=True)
    s_dir = prop_dir / "syntheses"
    s_dir.mkdir(parents=True, exist_ok=True)
    q_packs = []
    for sub_id in sorted({r.sub_theme_id for r in ok_rows}):
        path = q_dir / f"{sub_id}.md"
        path.write_text(scoring_context.build_question_pack(sub_id, ok_rows), encoding="utf-8")
        q_packs.append(path)

    def synth_one(qp: Path) -> None:
        out = s_dir / f"{qp.stem}.json"
        task = (f"Question pack: {qp.relative_to(ROOT).as_posix()}\n"
                f"Output path: {out.relative_to(ROOT).as_posix()}\n"
                f"Batch: {batch}\nWrite the synthesis as your instructions say.")
        _claude(job, "question-synthesist", task, out, f"synthesis {qp.stem}")

    with ThreadPoolExecutor(MAX_PARALLEL) as pool:
        list(pool.map(synth_one, q_packs))

    # Step 7: append, through the same script a person would run.
    _apply(job, spec, batch, "--syntheses")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--spec", required=True, help="path to a JobSpec JSON file")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    run(jobs.JobSpec.from_json(Path(args.spec).read_text(encoding="utf-8")))


if __name__ == "__main__":
    main()
