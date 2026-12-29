"""Tests for what the Themes table shows, the calls a click scores, and batching in long scoring jobs.

No Claude run, network or ledger write: the scorer, the apply step and the job starter are stubbed.
"""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
for p in ("app", "src", "src/pipelines"):
    sys.path.insert(0, str(ROOT / p))

import apply_proposals  # noqa: E402
import console_data as data  # noqa: E402
import regenerate_job as rj  # noqa: E402
import scoring_context  # noqa: E402
from components import table_view as tv  # noqa: E402
from portutils.research import jobs  # noqa: E402
from portutils.utils import config  # noqa: E402

ALL = ["Ann|d1", "Bob|d1", "Cat|d2", "*|d3"]


def test_hiding_every_speaker_hides_the_call_and_its_later_speakers():
    gone = tv.set_shown(["Ann|d1", "Bob|d1"], False, set(), ALL)
    assert gone == {"*|d1"}
    # Someone who only appears after a re-score stays hidden with the call.
    assert tv.is_hidden("Dan|d1", gone) and not tv.is_hidden("Cat|d2", gone)


def test_showing_one_speaker_of_a_hidden_call_keeps_the_others_hidden():
    assert tv.set_shown(["Ann|d1"], True, {"*|d1"}, ALL) == {"Bob|d1"}


def test_an_unscored_call_stays_hidden_once_scored():
    gone = tv.set_shown(["*|d3"], False, set(), ALL)
    assert gone == {"*|d3"} and tv.is_hidden("Eve|d3", gone)


def test_newest_keeps_order_and_bad_views_fall_back():
    cols = [{"key": k, "date": d} for k, d in (("a", "2026-12-01"), ("b", "2026-12-03"), ("c", "2026-12-02"))]
    assert [c["key"] for c in tv.newest(cols, 2)] == ["b", "c"]
    assert tv.as_view({"show": "odd", "limit": 7}) == tv.DEFAULT_VIEW


def test_score_calls_scores_whole_calls_and_never_replaces(monkeypatch):
    seen = []
    # Scoring must ask first: starting a job here would be a bug.
    monkeypatch.setattr(data, "start_scoring_job", seen.append)
    monkeypatch.setattr(data, "latest_job_status", lambda: None)
    monkeypatch.setattr(data, "claude_available", lambda: True)
    req, msg = data.score_calls(["podcasts/x/a", "podcasts/x/b"])
    assert not seen and msg == "" and req["calls"] == 2 and req["tokens"] > 0
    spec = jobs.JobSpec(**req["spec"])
    assert spec.docs == ["podcasts/x/a", "podcasts/x/b"]
    assert (spec.commentators, spec.sub_themes, spec.replace_approved) == ([], [], False)


def test_no_view_documents_ignores_targeted_refreshes(monkeypatch, tmp_path):
    def proposals(batch, doc, rows):
        (tmp_path / batch).mkdir(exist_ok=True)
        (tmp_path / batch / f"{doc}.json").write_text(json.dumps({"doc_id": doc, "proposals": rows}), encoding="utf-8")
    monkeypatch.setattr(data, "PROPOSALS_DIR", tmp_path)
    monkeypatch.setattr(data, "JOBS_DIR", tmp_path)
    proposals("job-1-b02", "none", [])
    proposals("job-1-b02", "some", [{}])
    proposals("job-2", "asked-about-one-speaker", [])
    (tmp_path / "job-1.spec.json").write_text("{}", encoding="utf-8")
    (tmp_path / "job-2.spec.json").write_text('{"commentators": ["Ann"]}', encoding="utf-8")
    assert data.no_view_documents() == {"none"}


def _run_job(monkeypatch, tmp_path, n, fail_from=None):
    # A regenerate job over n calls with everything outside the runner's own logic stubbed.
    docs = [f"podcasts/x/{i:03d}" for i in range(n)]
    applied, syntheses = [], []
    for name in ("PACKS", "PROPOSALS", "JOBS_DIR"):
        monkeypatch.setattr(rj, name, tmp_path / name)
    (tmp_path / "JOBS_DIR").mkdir()
    monkeypatch.setattr(rj, "ROOT", tmp_path)
    monkeypatch.setattr(data, "load_passages", lambda d: [{}])
    monkeypatch.setattr(scoring_context, "build_pack", lambda d, scope="": d)
    monkeypatch.setattr(scoring_context, "build_question_pack", lambda s, rows: str(len(rows)))

    def claude(job, agent, task, out, label):
        if agent == "question-synthesist":
            syntheses.append(int((tmp_path / task.split("Question pack: ")[1].split("\n")[0]).read_text()))
        elif fail_from is None or int(label[-3:]) < fail_from:
            out.write_text(json.dumps({"doc_id": label, "proposals": [{}]}), encoding="utf-8")
        return True

    def check(batch, replace_approved=False, model=""):
        files = list((tmp_path / "PROPOSALS" / batch).glob("*.json"))
        return [SimpleNamespace(row=SimpleNamespace(sub_theme_id="usd")) for _ in files], []

    def run_py(job, script, *args):
        applied.append(args)
        rows = len(list((tmp_path / "PROPOSALS" / args[1]).glob("*.json")))
        return f"appended {rows} proposed row(s)\n"

    monkeypatch.setattr(rj, "_claude", claude)
    monkeypatch.setattr(apply_proposals, "check_batch", check)
    monkeypatch.setattr(rj, "_run_py", run_py)
    rj.run(jobs.JobSpec(job_id="job-t", kind="regenerate", docs=docs))
    return json.loads((tmp_path / "JOBS_DIR" / "job-t.json").read_text(encoding="utf-8")), applied, syntheses


def test_short_job_applies_once_with_its_syntheses(monkeypatch, tmp_path):
    status, applied, syntheses = _run_job(monkeypatch, tmp_path, 4)
    assert (status["state"], status["counts"]["appended"]) == ("done", 4)
    assert applied == [("--batch", "job-t", "--apply", "--syntheses", "--model", config.default_scoring_model())]
    assert syntheses == [4]


def test_long_job_saves_each_batch_and_synthesises_once(monkeypatch, tmp_path):
    status, applied, syntheses = _run_job(monkeypatch, tmp_path, 60)
    assert status["state"] == "done"
    # 60 calls: three batches, then one apply that carries the syntheses and no rows.
    assert [a[1] for a in applied] == ["job-t-b01", "job-t-b02", "job-t-b03", "job-t"]
    assert ["--syntheses" in a for a in applied] == [False, False, False, True]
    assert syntheses == [60]
    c = status["counts"]
    assert (c["packs"], c["scored"], c["passed"], c["appended"]) == (60, 60, 60, 60)


def test_long_job_stops_when_claude_stops_but_keeps_finished_batches(monkeypatch, tmp_path):
    status, applied, _ = _run_job(monkeypatch, tmp_path, 60, fail_from=25)
    assert status["state"] == "failed" and "usage limit" in status["error"]
    assert [a[1] for a in applied] == ["job-t-b01"]
    assert status["counts"]["appended"] == 25


def test_time_estimate_matches_the_measured_job():
    # 25 calls took 12.5 minutes on 2026-12-24.
    assert 11 <= jobs.estimate_minutes(25) <= 14
    assert [len(b) for b in jobs.batches(["x"] * 60)] == [25, 25, 10]


def test_estimates_are_capped_by_the_questions_in_scope():
    # One refreshed cell: one call and one synthesis, never five.
    assert jobs.estimate_tokens(1, 1) == jobs.TOKENS_PER_CALL + jobs.TOKENS_PER_SYNTHESIS
    assert jobs.estimate_tokens(1) > jobs.estimate_tokens(1, 1)
    assert jobs.PARALLEL == rj.MAX_PARALLEL


def test_opus_is_the_default_and_sonnet_a_choice():
    ids = {m["key"]: m["id"] for m in config.scoring_models()}
    assert config.default_scoring_model() == ids["opus"] and "sonnet" in ids


def test_the_chosen_model_reaches_the_agents(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(rj, "JOBS_DIR", tmp_path)
    monkeypatch.setattr(rj.shutil, "which", lambda _n: "claude")
    monkeypatch.setattr(rj.subprocess, "run", lambda cmd, **k: (seen.append(cmd), SimpleNamespace(stdout="", stderr=""))[1])
    job = rj.Job(jobs.JobSpec(job_id="job-m", kind="regenerate", model="claude-sonnet-5-6"))
    rj._claude(job, "call-scorer", "task", tmp_path / "none.json", "x")
    assert seen[0][seen[0].index("--model") + 1] == "claude-sonnet-5-6"


def test_each_row_records_its_model(monkeypatch, tmp_path):
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "x.json").write_text(json.dumps({"doc_id": "d", "proposals": [{}]}), encoding="utf-8")
    row = SimpleNamespace(horizon="", confidence="", summary="", quote_spans={}, outcome={}, model="")
    monkeypatch.setattr(apply_proposals, "PROPOSALS", tmp_path)
    monkeypatch.setattr(data, "call_meta", lambda d: {"doc_title": "", "doc_date": ""})
    monkeypatch.setattr(data, "load_passages", lambda d: [])
    monkeypatch.setattr(apply_proposals, "check_proposal", lambda *a, **k: SimpleNamespace(
        row=row, notes=[], reasons=[], differs_from_approved=None))
    apply_proposals.check_batch("b", model="claude-sonnet-5-6")
    assert row.model == "claude-sonnet-5-6"


def test_nothing_is_asked_while_a_job_runs(monkeypatch):
    monkeypatch.setattr(data, "latest_job_status", lambda: {"state": "running", "heartbeat": jobs.now_iso()})
    req, msg = data.score_calls(["podcasts/x/a"])
    assert req is None and "already running" in msg


def test_the_start_box_uses_the_chosen_model_and_stays_open_when_refused(monkeypatch):
    from components import score_dialog as box
    seen, answer = [], [(True, "Started")]
    monkeypatch.setattr(data, "start_scoring_job", lambda spec: (seen.append(spec), answer[0])[1])
    monkeypatch.setattr(box, "ctx", SimpleNamespace(triggered_id="score-start"))
    req = {"spec": {"job_id": "old", "kind": "regenerate", "docs": ["d"]}}
    assert box.decide(1, 0, req, "claude-sonnet-5-6") == (None, "")
    assert seen[0].model == "claude-sonnet-5-6" and seen[0].job_id != "old" and seen[0].docs == ["d"]
    answer[0] = (False, "A job is already running")
    assert box.decide(1, 0, req, "claude-opus-5-5") == (box.no_update, "A job is already running")
    # Cancel starts nothing.
    monkeypatch.setattr(box, "ctx", SimpleNamespace(triggered_id="score-cancel"))
    assert box.decide(1, 1, req, "claude-opus-5-5") == (None, "") and len(seen) == 2
