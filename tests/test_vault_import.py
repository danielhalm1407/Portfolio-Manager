"""Tests for the vault transcript import: parsing, the duplicate rules, and safe writing.

The planning functions are pure, so most of these run on made-up text. The write test uses a
temporary folder; nothing here reads the real vault or data/raw.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "pipelines"))

import import_vault_transcripts as pipeline  # noqa: E402
from portutils.ingestion import vault_transcripts as vt  # noqa: E402

REGISTERED = {"barclays_brief"}


def _vault(guid="g1", title="Rates: what's next?", body="Speaker 1: Hello.\n\nSpeaker 2: Hi.",
           path="barclays_brief/a.txt", source="barclays_brief", published="'2026-12-02T01:30:00+00:00'"):
    text = (f"---\nguid: {guid}\npublished: {published}\nsource: {source}\n"
            f"title: \"{title}\"\ntranscript_method: feed_tag\nepisode_url: https://example.com/e\n---\n\n{body}\n")
    return vt.parse_transcript(text, path)


def _imported(rec):
    # What the record looks like once written and read back from data/raw.
    return vt.parse_transcript(vt.render(rec, "Barclays"), vt.dest_for(rec))


def _statuses(items):
    return [i.status for i in items]


def test_round_trip_keeps_identity_text_time_and_provenance():
    rec = _vault()
    back = _imported(rec)
    assert not back.error
    assert (back.key, back.body_hash) == (rec.key, rec.body_hash)
    assert back.meta["published"].isoformat() == "2026-12-02T01:30:00+00:00"
    assert back.meta["episode_url"] == "https://example.com/e"
    assert back.meta["body_sha256"] == rec.body_hash
    # 01:30 UTC is still the previous evening in New York, as in the feed pipeline's own names.
    assert back.path == "barclays_brief/2026-12-01_rates-what-s-next.md"


def test_missing_episode_is_copied_once_then_never_again():
    rec = _vault()
    assert _statuses(vt.plan_import([rec], [], REGISTERED)) == ["copy"]
    assert _statuses(vt.plan_import([rec], [_imported(rec)], REGISTERED)) == ["have"]


def test_retitled_episode_is_recognised_by_guid():
    old = _imported(_vault(title="Original title"))
    assert _statuses(vt.plan_import([_vault(title="New title")], [old], REGISTERED)) == ["have"]


def test_line_endings_and_show_notes_do_not_count_as_a_change():
    rec = _vault()
    text = vt.render(rec, "Barclays").replace("_None._", "Other notes").replace("\n", "\r\n")
    old = vt.parse_transcript(text, vt.dest_for(rec))
    assert old.show_notes == "Other notes"
    assert _statuses(vt.plan_import([rec], [old], REGISTERED)) == ["have"]


def test_changed_body_is_reported_not_copied():
    old = _imported(_vault())
    assert _statuses(vt.plan_import([_vault(body="Speaker 1: Different.")], [old], REGISTERED)) == ["changed"]


def test_collisions_with_disk_and_between_new_files():
    a, b = _vault(guid="g1", path="a.txt"), _vault(guid="g2", path="b.txt")
    assert _statuses(vt.plan_import([b], [_imported(a)], REGISTERED)) == ["collision"]
    assert _statuses(vt.plan_import([a, b], [], REGISTERED)) == ["collision", "collision"]


def test_vault_duplicates():
    a, same = _vault(path="a.txt"), _vault(path="b.txt")
    differs = _vault(path="b.txt", body="Speaker 1: Different.")
    assert _statuses(vt.plan_import([a, same], [], REGISTERED)) == ["copy", "duplicate"]
    assert _statuses(vt.plan_import([a, differs], [], REGISTERED)) == ["duplicate", "duplicate"]


def test_unusable_files_are_reported():
    assert vt.parse_transcript("no front matter", "x").error
    bad = [_vault(guid="''"), _vault(body=""), _vault(published="'2026-12-02T01:30:00'"), _vault(published="soon")]
    assert _statuses(vt.plan_import(bad, [], REGISTERED)) == ["invalid"] * 4
    assert _statuses(vt.plan_import([_vault(source="new_show")], [], REGISTERED)) == ["unregistered"]


def test_write_verifies_and_never_overwrites(tmp_path):
    items = vt.plan_import([_vault()], [], REGISTERED)
    assert pipeline.write_items(items, tmp_path) == []
    path = tmp_path / items[0].dest
    path.write_text("mine", encoding="utf-8")
    assert len(pipeline.write_items(items, tmp_path)) == 1
    assert path.read_text(encoding="utf-8") == "mine"
