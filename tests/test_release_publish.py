# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Verify release safety without a live GitHub write."""

import importlib
import json
import sys
import zipfile
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from starter_fixture import bake_generator, bake_starter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
publisher: Any = importlib.import_module("release_publish")

COMMIT = "a" * 40
REPO = "example/project"
VERSION = "1.2.3"


@pytest.fixture
def candidate(tmp_path: Path) -> tuple[Path, str]:
    directory = tmp_path / "fixture"
    directory.mkdir()
    archive = directory / "source-v1.2.3.zip"
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.comment = COMMIT.encode("ascii")
        zipped.writestr("README.md", "Synthetic candidate")
    digest = publisher.sha256(archive)
    (directory / "SHA256SUMS").write_text(f"{digest}  {archive.name}\n")
    (directory / "release.json").write_text(
        json.dumps(
            {
                "commit": COMMIT,
                "version": VERSION,
                "archive": archive.name,
                "sha256": digest,
            }
        )
    )
    return directory, digest


def test_candidate_rejects_corruption(candidate: tuple[Path, str]) -> None:
    directory, digest = candidate
    assert len(publisher.verify_candidate(directory, COMMIT, VERSION, digest)) == 3
    (directory / "source-v1.2.3.zip").write_bytes(b"changed")
    with pytest.raises(ValueError, match="archive checksum"):
        publisher.verify_candidate(directory, COMMIT, VERSION, digest)


def test_candidate_rejects_unexpected_file(candidate: tuple[Path, str]) -> None:
    directory, digest = candidate
    (directory / "extra.txt").write_text("extra")
    with pytest.raises(ValueError, match="Unexpected candidate"):
        publisher.verify_candidate(directory, COMMIT, VERSION, digest)


@pytest.fixture
def boundary(
    monkeypatch: pytest.MonkeyPatch, candidate: tuple[Path, str]
) -> dict[str, Any]:
    directory, digest = candidate
    state: dict[str, Any] = {"tag": None, "record": None, "writes": []}
    monkeypatch.setattr(publisher, "verify_main", Mock())
    monkeypatch.setattr(publisher, "verify_versions", Mock())
    monkeypatch.setattr(publisher, "verify_ci", Mock(return_value=42))
    monkeypatch.setattr(publisher, "download_candidate", Mock())
    monkeypatch.setattr(
        publisher, "verify_candidate", Mock(return_value=list(directory.iterdir()))
    )
    monkeypatch.setattr(publisher, "existing_release", lambda *_: state["record"])
    monkeypatch.setattr(publisher, "tag_commit", lambda *_: state["tag"])
    monkeypatch.setattr(publisher, "verify_assets", Mock())

    def command(*args: str) -> str:
        state["writes"].append(args)
        if args[:3] == ("gh", "release", "create"):
            state["record"] = {
                "draft": True,
                "prerelease": False,
                "target_commitish": COMMIT,
            }
        elif args[:3] == ("gh", "release", "edit"):
            state["record"]["draft"] = False
            state["tag"] = COMMIT
        else:
            raise AssertionError(args)
        return ""

    monkeypatch.setattr(publisher, "command", command)
    state["request"] = publisher.ReleaseRequest(REPO, COMMIT, VERSION, "123", digest)
    return state


def test_read_only_verification(boundary: dict[str, Any], tmp_path: Path) -> None:
    assert "no changes" in publisher.publish(
        tmp_path, boundary["request"], tmp_path, write=False
    )
    assert not boundary["writes"]


def test_new_release_is_verified_before_publication(
    boundary: dict[str, Any], tmp_path: Path
) -> None:
    assert (
        publisher.publish(tmp_path, boundary["request"], tmp_path, write=True)
        == "Published and verified v1.2.3"
    )
    assert [x[:3] for x in boundary["writes"]] == [
        ("gh", "release", "create"),
        ("gh", "release", "edit"),
    ]
    assert "--draft" in boundary["writes"][0]
    assert publisher.verify_assets.call_count == 2


def test_exact_existing_release_is_noop(
    boundary: dict[str, Any], tmp_path: Path
) -> None:
    boundary["record"] = {"draft": False, "prerelease": False}
    boundary["tag"] = COMMIT
    assert "Existing release matches" in publisher.publish(
        tmp_path, boundary["request"], tmp_path, write=True
    )
    assert not boundary["writes"]


def test_mismatched_tag_rejected(boundary: dict[str, Any], tmp_path: Path) -> None:
    boundary["tag"] = "b" * 40
    with pytest.raises(ValueError, match="different commit"):
        publisher.publish(tmp_path, boundary["request"], tmp_path, write=True)
    assert not boundary["writes"]


def test_existing_draft_rejected(boundary: dict[str, Any], tmp_path: Path) -> None:
    boundary["record"] = {"draft": True, "prerelease": False}
    with pytest.raises(ValueError, match="manual reconciliation"):
        publisher.publish(tmp_path, boundary["request"], tmp_path, write=True)
    assert not boundary["writes"]


def test_failed_draft_asset_verification_never_publishes(
    boundary: dict[str, Any], tmp_path: Path
) -> None:
    publisher.verify_assets.side_effect = ValueError("Asset verification failed")
    with pytest.raises(ValueError, match="Asset verification"):
        publisher.publish(tmp_path, boundary["request"], tmp_path, write=True)
    assert len(boundary["writes"]) == 1
    assert boundary["record"]["draft"]


def test_failed_ci_never_writes(boundary: dict[str, Any], tmp_path: Path) -> None:
    publisher.verify_ci.side_effect = ValueError("Required checks failed")
    with pytest.raises(ValueError, match="Required checks"):
        publisher.publish(tmp_path, boundary["request"], tmp_path, write=True)
    assert not boundary["writes"]


def test_candidate_run_must_match_main(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        publisher,
        "api",
        lambda _: {
            "head_sha": COMMIT,
            "head_branch": "develop",
            "repository": {"full_name": REPO},
            "head_repository": {"full_name": REPO},
            "path": ".github/workflows/release-preparation.yml",
            "event": "push",
            "status": "completed",
            "conclusion": "success",
        },
    )
    remote = Mock()
    monkeypatch.setattr(publisher, "command", remote)
    with pytest.raises(ValueError, match="exact-main"):
        publisher.download_candidate(REPO, COMMIT, "123", tmp_path)
    remote.assert_not_called()


def test_generated_publisher(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CI", "true")
    generator = bake_generator(tmp_path / "generator")
    project = bake_starter(generator, tmp_path / "project", "typescript")
    for root in (generator, project):
        assert (root / "scripts/release_publish.py").is_file()
        assert (root / "scripts/release_publish.py").read_text().split(
            '"""Publish only', 1
        )[1] == (ROOT / "scripts/release_publish.py").read_text().split(
            '"""Publish only', 1
        )[
            1
        ]
    assert (generator / ".github/workflows/release-publish.yml").is_file()
    assert (generator / "release-policy.json").is_file()
    assert not (project / ".github/workflows/release-publish.yml").exists()


@pytest.mark.parametrize(
    "failure",
    ["missing-check", "failed-check", "missing-workflow", "failed-workflow", None],
)
def test_required_production_ci(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, failure: str | None
) -> None:
    policy = {
        "required_pr_checks": ["CLAAssistant", "tests"],
        "required_push_workflows": [".github/workflows/tests.yml"],
    }
    monkeypatch.setattr(publisher, "git", lambda *_: json.dumps(policy))
    checks = [
        {"name": name, "status": "COMPLETED", "conclusion": "SUCCESS"}
        for name in policy["required_pr_checks"]
    ]
    if failure == "missing-check":
        checks.pop()
    if failure == "failed-check":
        checks[0]["conclusion"] = "FAILURE"
    monkeypatch.setattr(
        publisher,
        "command",
        lambda *_: json.dumps(
            {
                "state": "MERGED",
                "mergeCommit": {"oid": COMMIT},
                "headRefOid": "b" * 40,
                "statusCheckRollup": checks,
            }
        ),
    )
    runs = [
        {
            "id": 1,
            "head_sha": COMMIT,
            "head_branch": "main",
            "event": "push",
            "repository": {"full_name": REPO},
            "path": ".github/workflows/tests.yml",
            "status": "completed",
            "conclusion": "failure" if failure == "failed-workflow" else "success",
        }
    ]
    if failure == "missing-workflow":
        runs.clear()

    def listing(endpoint: str, key: str = "") -> list[dict[str, Any]]:
        if key == "workflow_runs":
            return runs
        assert endpoint.endswith("/pulls")
        return [
            {
                "number": 42,
                "merge_commit_sha": COMMIT,
                "merged_at": "synthetic",
                "base": {"ref": "main", "repo": {"full_name": REPO}},
                "head": {
                    "ref": "develop",
                    "sha": "b" * 40,
                    "repo": {"full_name": REPO},
                },
            }
        ]

    monkeypatch.setattr(publisher, "pages", listing)
    if failure:
        with pytest.raises(ValueError, match=r"Required|Production PR checks"):
            publisher.verify_ci(tmp_path, REPO, COMMIT)
    else:
        assert publisher.verify_ci(tmp_path, REPO, COMMIT) == 42
