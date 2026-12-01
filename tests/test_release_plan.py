# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release planning and source packaging regressions on disposable repositories."""

import hashlib
import json
import runpy
import stat
import subprocess
import zipfile
from pathlib import Path

import pytest

from starter_fixture import bake_generator, bake_starter

ROOT = Path(__file__).resolve().parents[1]
TOOLS = runpy.run_path(str(ROOT / "scripts/release_plan.py"))


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


def commit(root: Path, message: str) -> str:
    # Synthetic fixture history only. No project commits or remote operations.
    git(root, "add", "-A")
    git(root, "commit", "--allow-empty", "-m", message)
    return git(root, "rev-parse", "HEAD")


@pytest.fixture
def repository(tmp_path: Path) -> tuple[Path, str]:
    root = tmp_path / "fixture"
    root.mkdir()
    git(root, "init", "-b", "main")
    git(root, "config", "user.name", "Synthetic Test")
    git(root, "config", "user.email", "test@example.invalid")
    (root / "Makefile").write_text("VERSION := 1.2.3\n")
    (root / "pyproject.toml").write_text('[project]\nversion = "1.2.3"\n')
    (root / "cookiecutter.json").write_text('{"version":"0.1.0"}\n')
    return root, commit(root, "chore: synthetic baseline")


@pytest.mark.parametrize(
    "message,impact,version",
    [
        ("docs: explain", "none", "1.2.3"),
        ("ci: test changes", "none", "1.2.3"),
        ("fix: correct behavior", "patch", "1.2.4"),
        ("perf(core): improve speed", "patch", "1.2.4"),
        ("feat: add behavior", "minor", "1.3.0"),
        ("feat(core)!: change API", "major", "2.0.0"),
        ("fix: change API\n\nBREAKING CHANGE: incompatible", "major", "2.0.0"),
        ("legacy subject", "none", "1.2.3"),
    ],
)
def test_semantic_plan(
    repository: tuple[Path, str], message: str, impact: str, version: str
) -> None:
    root, baseline = repository
    head = commit(root, message)
    result = TOOLS["release_plan"](root, baseline, "1.2.3", "1.2.3")
    assert result["impact"] == impact
    assert result["proposed_version"] == version
    assert result["target_commit"] == head
    assert not git(root, "status", "--porcelain")
    assert not git(root, "tag", "--list")
    assert "cookiecutter.json:version" not in result["version_files"]


def test_version_drift_rejected(repository: tuple[Path, str]) -> None:
    root, baseline = repository
    (root / "Makefile").write_text("VERSION := 9.9.9\n")
    commit(root, "fix: invalid metadata")
    with pytest.raises(ValueError, match="Version mismatch"):
        TOOLS["release_plan"](root, baseline, "1.2.3", "1.2.3")


def test_requires_real_baseline(repository: tuple[Path, str]) -> None:
    root, baseline = repository
    with pytest.raises(ValueError, match="full commit"):
        TOOLS["release_plan"](root, baseline[:7], "1.2.3", "1.2.3")
    with pytest.raises(ValueError, match="older"):
        TOOLS["release_plan"](root, baseline, "2.0.0", "1.2.3")


def test_existing_unpublished_version_is_not_bumped_again(
    repository: tuple[Path, str],
) -> None:
    root, baseline = repository
    (root / "Makefile").write_text("VERSION := 1.3.0\n")
    (root / "pyproject.toml").write_text('[project]\nversion = "1.3.0"\n')
    commit(root, "feat: pending release")
    result = TOOLS["release_plan"](root, baseline, "1.2.3", "1.3.0")
    assert result["proposed_version"] == "1.3.0"
    assert result["release_candidate"]
    assert not result["version_change_required"]


def test_source_package_is_exact_and_immutable(
    repository: tuple[Path, str], tmp_path: Path
) -> None:
    root, baseline = repository
    (root / "untracked.txt").write_text("not part of release")
    out = tmp_path / "release"
    result = TOOLS["package_source"](root, baseline, "1.2.3", out)
    asset = result["assets"][0]
    archive = out / asset["name"]
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == asset["sha256"]
    assert archive.stat().st_size == asset["bytes"]
    assert json.loads((out / "release.json").read_text())["commit"] == baseline
    with zipfile.ZipFile(archive) as packaged:
        assert "Makefile" in packaged.namelist()
        assert "untracked.txt" not in packaged.namelist()
    with pytest.raises(ValueError, match="already exist"):
        TOOLS["package_source"](root, baseline, "1.2.3", out)
    assert not git(root, "tag", "--list")


def test_credential_filename_rejected(
    repository: tuple[Path, str], tmp_path: Path
) -> None:
    root, _ = repository
    (root / ".env.synthetic").write_text("fixture only")
    head = commit(root, "test: synthetic unsafe path")
    with pytest.raises(ValueError, match="unsafe release path"):
        TOOLS["package_source"](root, head, "1.2.3", tmp_path / "release")
    assert not (tmp_path / "release").exists()


def test_generated_release_tool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CI", "true")
    generator = bake_generator(tmp_path / "generator")
    project = bake_starter(generator, tmp_path / "project", "typescript")
    for root in (generator, project):
        generated = root / "scripts/release_plan.py"
        assert generated.is_file()
        assert (
            generated.read_text().split('"""Calculate', 1)[1]
            == (ROOT / "scripts/release_plan.py")
            .read_text()
            .split('"""Calculate', 1)[1]
        )
        assert "release-plan:" in (root / "Makefile").read_text()
        assert "package-source:" in (root / "Makefile").read_text()


def test_internal_symlink_allowed_external_symlink_rejected(
    repository: tuple[Path, str], tmp_path: Path
) -> None:
    root, _ = repository
    (root / "nested").mkdir()
    (root / "nested" / "Makefile").symlink_to("../Makefile")
    head = commit(root, "test: internal symlink")
    TOOLS["package_source"](root, head, "1.2.3", tmp_path / "safe")
    (root / "nested" / "external").symlink_to("../../outside")
    head = commit(root, "test: external symlink")
    with pytest.raises(ValueError, match="Unsafe release symlink"):
        TOOLS["package_source"](root, head, "1.2.3", tmp_path / "unsafe")


def test_internal_directory_symlink(
    repository: tuple[Path, str], tmp_path: Path
) -> None:
    root, _ = repository
    (root / "shared" / "nested").mkdir(parents=True)
    (root / "shared" / "nested" / "file.txt").write_text("fixture")
    (root / "template").mkdir()
    (root / "template" / "includes").symlink_to("../shared", target_is_directory=True)
    head = commit(root, "test: shared template directory")
    output = tmp_path / "safe-directory"
    TOOLS["package_source"](root, head, "1.2.3", output)
    with zipfile.ZipFile(output / "source-v1.2.3.zip") as archive:
        assert archive.read("template/includes") == b"../shared"
        assert archive.read("shared/nested/file.txt") == b"fixture"
    (root / "shared" / "nested" / "link").symlink_to("file.txt")
    head = commit(root, "test: nested link within shared directory")
    with pytest.raises(ValueError, match="Unsafe release symlink"):
        TOOLS["package_source"](root, head, "1.2.3", tmp_path / "unsafe-directory")


def test_source_zip_rejects_unsafe_link(tmp_path: Path) -> None:
    head = "a" * 40
    path = tmp_path / "source-v1.2.3.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.comment = head.encode("ascii")
        info = zipfile.ZipInfo("template/link")
        info.create_system = 3
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(info, "../../outside")
    with pytest.raises(ValueError, match="Unsafe release symlink"):
        TOOLS["verify_candidate_archive"](path, head, "1.2.3", {"kind": "source"})
