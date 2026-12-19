"""Tests for portutils.research.jobs (PAUL plan 17-10): scope, filtering, status and command lines."""

from datetime import datetime, timedelta, timezone

from portutils.research import jobs


def _spec(**kw):
    return jobs.JobSpec(job_id="job-x", kind="regenerate", **kw)


def _prop(who="Ann Lee", sub="fed_path", pids=("d#p001",)):
    return {"commentator": who, "sub_theme_id": sub,
            "quotes": [{"passage_id": p, "text": "x"} for p in pids]}


def test_spec_round_trips_and_ignores_unknown_keys():
    s = _spec(docs=["podcasts/a/b"], sub_themes=["fed_path"], replace_approved=True)
    back = jobs.JobSpec.from_json(s.to_json().replace('"kind"', '"future_field": 1, "kind"'))
    assert back == s


def test_new_job_id_is_sortable_and_file_safe():
    jid = jobs.new_job_id(datetime(2026, 12, 18, 21, 30, 5, tzinfo=timezone.utc))
    assert jid == "job-20261218-213005"


def test_filter_payload_unscoped_keeps_everything():
    payload = {"doc_id": "d", "proposals": [_prop(), _prop(who="Bo")]}
    kept, dropped = jobs.filter_payload(payload, _spec())
    assert dropped == 0 and kept["proposals"] == payload["proposals"]


def test_filter_payload_by_speaker_question_and_passages():
    payload = {"doc_id": "d", "proposals": [
        _prop(),                                  # in scope
        _prop(who="  ann   LEE "),                # same speaker, different spacing and case
        _prop(who="Bo"),                          # wrong speaker
        _prop(sub="oil"),                         # wrong question
        _prop(pids=("d#p001", "d#p009")),         # one quote outside the allowed passages
    ]}
    spec = _spec(commentators=["Ann Lee"], sub_themes=["fed_path"], passages=["d#p001", "d#p002"])
    kept, dropped = jobs.filter_payload(payload, spec)
    assert len(kept["proposals"]) == 2 and dropped == 3


def test_filter_payload_by_column_pairs_speaker_with_call():
    # Speaker A is in scope only in call d1, so the same speaker in call d2 is dropped.
    spec = _spec(columns=["Ann Lee|d1"])
    kept1, d1 = jobs.filter_payload({"doc_id": "d1", "proposals": [_prop(), _prop(who="Bo")]}, spec)
    kept2, d2 = jobs.filter_payload({"doc_id": "d2", "proposals": [_prop()]}, spec)
    assert len(kept1["proposals"]) == 1 and d1 == 1
    assert kept2["proposals"] == [] and d2 == 1


def test_scope_note_empty_when_unscoped_and_lists_restrictions():
    assert jobs.scope_note(_spec()) == ""
    note = jobs.scope_note(_spec(commentators=["Ann Lee"], sub_themes=["fed_path"], passages=["d#p004"]),
                           {"fed_path": "Fed path"})
    assert "Ann Lee" in note and "`fed_path` Fed path" in note and "p004" in note


def test_is_live_needs_running_state_and_fresh_heartbeat():
    now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
    st = {"state": "running", "heartbeat": now.isoformat()}
    assert jobs.is_live(st, now + timedelta(minutes=1))
    assert not jobs.is_live(st, now + jobs.STALE_AFTER + timedelta(seconds=1))
    assert not jobs.is_live({**st, "state": "done"}, now)
    assert not jobs.is_live(None, now)


def test_progress_text():
    assert jobs.progress_text({"state": "running", "step": "score", "counts": {"packs": 3, "scored": 1}}) \
        == "Scoring 1/3 calls…"
    assert jobs.progress_text({"state": "done", "counts": {"new_calls": 2, "appended": 7}}) \
        == "Done: 2 new calls, 7 proposed"
    assert jobs.progress_text({"state": "failed", "error": "boom"}) == "Failed: boom"


def test_claude_command_is_read_write_only():
    cmd = jobs.claude_command("call-scorer", "task", "claude")
    assert cmd[:3] == ["claude", "-p", "task"]
    i = cmd.index("--allowedTools")
    assert cmd[i + 1:i + 3] == ["Read", "Write"]
    assert "--agent" in cmd and cmd[cmd.index("--agent") + 1] == "call-scorer"
