"""Seal verification (score.py), git pre-flight and the one-shot guard (run_test_once.py). No database, no TEST data."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from scripts.run_test_once import Refused, append_log, check_git, check_one_shot, read_log
from scripts.score import verify_seal

LABELS_LF = "claim_id,decision,rule_id,note\nC1,APPROVE,R00,ok\nC2,REJECT,R05,personal\n"


def make_split(tmp_path: Path, labels: str = LABELS_LF, crlf: bool = False) -> Path:
    split = tmp_path / "test"
    split.mkdir()
    (split / "labels.csv").write_bytes((labels.replace("\n", "\r\n") if crlf else labels).encode())
    (split / "claims.jsonl").write_text("\n".join(json.dumps({"claim_form": {"claim_id": cid}}) for cid in ("C1", "C2")) + "\n", encoding="utf-8")
    return split / "labels.csv"


def write_seal(tmp_path: Path, digest: str) -> Path:
    seal = tmp_path / "SEAL.md"
    seal.write_text(f"# Seal\n\nlabels.csv sha256: {digest}\n", encoding="utf-8")
    return seal


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def test_seal_accepts_matching_hash(tmp_path):
    labels = make_split(tmp_path)
    info = verify_seal(labels, write_seal(tmp_path, sha(LABELS_LF)))
    assert info["labels"] == 2 and info["hash_form"] == "raw"


def test_seal_accepts_lf_hash_for_a_crlf_checkout(tmp_path):
    labels = make_split(tmp_path, crlf=True)
    assert verify_seal(labels, write_seal(tmp_path, sha(LABELS_LF)))["hash_form"] == "lf-normalised"


def test_seal_rejects_edited_labels(tmp_path):
    labels = make_split(tmp_path)
    seal = write_seal(tmp_path, sha(LABELS_LF))
    labels.write_text(LABELS_LF.replace("REJECT", "APPROVE"), encoding="utf-8", newline="\n")
    with pytest.raises(SystemExit, match="SEAL MISMATCH"):
        verify_seal(labels, seal)


def test_seal_rejects_missing_file_and_missing_hash(tmp_path):
    labels = make_split(tmp_path)
    with pytest.raises(SystemExit, match="seal file missing"):
        verify_seal(labels, tmp_path / "SEAL.md")
    empty = tmp_path / "SEAL.md"
    empty.write_text("sealed, trust me\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="no SHA-256"):
        verify_seal(labels, empty)


def test_seal_rejects_partial_labels(tmp_path):
    labels = make_split(tmp_path, labels="claim_id,decision,rule_id,note\nC1,APPROVE,R00,ok\n")
    with pytest.raises(SystemExit, match="1 of 2 claims labelled"):
        verify_seal(labels, write_seal(tmp_path, sha("claim_id,decision,rule_id,note\nC1,APPROVE,R00,ok\n")))


def git(path: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=path, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.email", "t@example.com")
    git(path, "config", "user.name", "t")
    (path / "a.txt").write_text("x", encoding="utf-8")
    git(path, "add", ".")
    git(path, "commit", "-q", "-m", "init")
    return path


def test_git_check_passes_on_clean_main(repo):
    assert len(check_git(repo, check_remote=False)) == 40


def test_git_check_refuses_dirty_tree_and_other_branch(repo):
    (repo / "a.txt").write_text("changed", encoding="utf-8")
    with pytest.raises(Refused, match="not clean"):
        check_git(repo, check_remote=False)
    git(repo, "checkout", "-q", "--", "a.txt")
    git(repo, "checkout", "-q", "-b", "feature")
    with pytest.raises(Refused, match="must run on main"):
        check_git(repo, check_remote=False)


def test_one_shot_guard_and_logged_override(tmp_path):
    log, official = tmp_path / "log.jsonl", tmp_path / "test_predictions.csv"
    check_one_shot(None, log, official)  # first run is allowed
    append_log({"event": "started", "git_sha": "abc"}, log)
    with pytest.raises(Refused, match="already exists"):
        check_one_shot(None, log, official)
    with pytest.raises(Refused, match="at least 10 characters"):
        check_one_shot("oops", log, official)
    check_one_shot("rerun after fixing the cache path, as agreed", log, official)
    assert [e["event"] for e in read_log(log)] == ["started"]


def test_existing_official_file_blocks_a_second_run(tmp_path):
    official = tmp_path / "test_predictions.csv"
    official.write_text("claim_id,decision,rule_id\n", encoding="utf-8")
    with pytest.raises(Refused):
        check_one_shot(None, tmp_path / "none.jsonl", official)
