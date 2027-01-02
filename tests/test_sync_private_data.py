"""Tests for the transcript sync between computers.

Two made-up "computers" share a local bare git repo standing in for GitHub. Nothing here touches the
network, the real transcripts or the real private repo.
"""

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "pipelines"))

import sync_private_data as pipeline  # noqa: E402

RAW = "raw/commentary/podcasts/show/a.md"
PASSAGE = "processed/commentary/passages/a.jsonl"


def _git(*args, cwd):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                   cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def computers(tmp_path, monkeypatch):
    # The stand-in for GitHub needs one commit, as the real repo has its README.
    remote = tmp_path / "remote.git"
    seed = tmp_path / "seed"
    _git("init", "-q", "--bare", "-b", "main", str(remote), cwd=tmp_path)
    _git("clone", "-q", str(remote), str(seed), cwd=tmp_path)
    (seed / ".gitattributes").write_text("* -text\n")
    _git("add", "-A", cwd=seed)
    _git("commit", "-q", "-m", "seed", cwd=seed)
    _git("push", "-q", "origin", "HEAD:main", cwd=seed)
    for key in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{key}_NAME", "t")
        monkeypatch.setenv(f"GIT_{key}_EMAIL", "t@example.com")
    monkeypatch.setattr(pipeline, "is_private", lambda url: True)
    monkeypatch.setattr(pipeline, "is_ignored", lambda path: True)

    class Computer:
        def __init__(self, name):
            self.root, self.clone = tmp_path / name, tmp_path / f"{name}-clone"

        def path(self, rel):
            return self.root / rel

        def write(self, rel, data):
            self.path(rel).parent.mkdir(parents=True, exist_ok=True)
            self.path(rel).write_bytes(data)

        def sync(self, apply=True):
            monkeypatch.setattr(pipeline, "FOLDERS", {
                p: self.root / p for p in ("raw/commentary", "processed/commentary")})
            return pipeline.sync(self.clone, str(remote), apply)

    return Computer("laptop"), Computer("pc")


def test_files_reach_the_other_computer_byte_for_byte(computers):
    laptop, pc = computers
    laptop.write(RAW, b"one\r\ntwo\n")
    assert laptop.sync() == 0 and pc.sync() == 0
    assert pc.path(RAW).read_bytes() == b"one\r\ntwo\n"
    # And back the other way.
    pc.write(PASSAGE, b"{}\n")
    assert pc.sync() == 0 and laptop.sync() == 0
    assert laptop.path(PASSAGE).read_bytes() == b"{}\n"


def test_an_edit_to_a_processed_file_wins_over_the_old_copy(computers):
    laptop, pc = computers
    laptop.write(PASSAGE, b"old")
    laptop.sync(), pc.sync()
    pc.write(PASSAGE, b"new")
    assert pc.sync() == 0 and laptop.sync() == 0
    assert laptop.path(PASSAGE).read_bytes() == b"new"


def test_edits_on_both_sides_are_reported_and_left_alone(computers):
    laptop, pc = computers
    laptop.write(PASSAGE, b"old")
    laptop.sync(), pc.sync()
    laptop.write(PASSAGE, b"laptop")
    pc.write(PASSAGE, b"pc")
    assert laptop.sync() == 0
    # Twice: a conflict must not resolve itself on the next run.
    assert pc.sync() == 1 and pc.sync() == 1
    assert pc.path(PASSAGE).read_bytes() == b"pc"


def test_a_raw_transcript_is_never_overwritten():
    assert pipeline.plan({RAW: "new"}, {RAW: "old"}, {RAW: "old"}) == {RAW: "conflict"}
    assert pipeline.plan({RAW: "old"}, {RAW: "new"}, {RAW: "old"}) == {RAW: "conflict"}


def test_bank_files_are_not_picked_up(computers):
    laptop, pc = computers
    laptop.write("raw/commentary/from_2026.csv", b"statement")
    laptop.write("raw/commentary/Portfolio History/x.md", b"statement")
    laptop.write(RAW, b"text")
    laptop.sync(), pc.sync()
    assert [p.name for p in pc.root.rglob("*") if p.is_file()] == ["a.md"]


def test_nothing_is_sent_unless_the_repo_is_confirmed_private(computers, monkeypatch):
    laptop, pc = computers
    monkeypatch.setattr(pipeline, "is_private", lambda url: False)
    laptop.write(RAW, b"text")
    assert laptop.sync() == 1
    assert not (laptop.clone / RAW).exists()


def test_nothing_lands_if_the_public_repo_would_track_it(computers, monkeypatch):
    laptop, pc = computers
    laptop.write(RAW, b"text")
    laptop.sync()
    monkeypatch.setattr(pipeline, "is_ignored", lambda path: False)
    assert pc.sync() == 1
    assert not pc.path(RAW).exists()


def test_a_failed_push_is_retried(computers, monkeypatch):
    laptop, pc = computers
    laptop.write(RAW, b"text")
    real = pipeline.git

    def no_push(clone, *args):
        if args[0] == "push":
            raise subprocess.CalledProcessError(1, ["git", "push"])
        return real(clone, *args)

    monkeypatch.setattr(pipeline, "git", no_push)
    with pytest.raises(subprocess.CalledProcessError):
        laptop.sync()
    monkeypatch.setattr(pipeline, "git", real)
    assert laptop.sync() == 0 and pc.sync() == 0
    assert pc.path(RAW).read_bytes() == b"text"


def test_a_dry_run_changes_nothing(computers):
    laptop, pc = computers
    laptop.write(RAW, b"text")
    assert laptop.sync(apply=False) == 0
    assert not laptop.clone.exists()


@pytest.mark.parametrize("status, private", [(404, True), (200, False), (500, False)])
def test_private_means_github_hides_it_from_strangers(monkeypatch, status, private):
    monkeypatch.setattr(pipeline.requests, "get",
                        lambda url, timeout: type("R", (), {"status_code": status})())
    assert pipeline.is_private("https://github.com/o/r.git") is private
