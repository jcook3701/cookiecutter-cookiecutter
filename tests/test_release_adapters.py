# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Verify package adapter boundaries using synthetic archives and repositories."""

import base64
import csv
import hashlib
import importlib
import io
import json
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
plan: Any = importlib.import_module("release_plan")
publish: Any = importlib.import_module("release_publish")

COMMIT = "a" * 40
VERSION = "1.2.3"
PYTHON: dict[str, object] = {"kind": "python", "package": "example_pkg"}
GALAXY: dict[str, object] = {
    "kind": "galaxy",
    "namespace": "example",
    "collection": "tools",
}


def metadata(version: str = VERSION) -> bytes:
    return f"Metadata-Version: 2.4\nName: example-pkg\nVersion: {version}\n".encode()


def wheel(path: Path, problem: str = "") -> None:
    prefix = f"example_pkg-{VERSION}.dist-info"
    record = f"{prefix}/RECORD"
    files = {
        "example_pkg/__init__.py": b"",
        f"{prefix}/METADATA": metadata("9.9.9" if problem == "version" else VERSION),
        f"{prefix}/WHEEL": b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
    }
    if problem == "unsafe":
        files["../outside"] = b"outside"
    rows = io.StringIO(newline="")
    writer = csv.writer(rows)
    for name, data in files.items():
        digest = (
            base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
        )
        if problem == "hash" and name.endswith("__init__.py"):
            digest = "invalid"
        writer.writerow([name, f"sha256={digest}", len(data)])
    writer.writerow([record, "", ""])
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
        archive.writestr(record, rows.getvalue())


def write_tar(path: Path, files: dict[str, bytes], link: bool = False) -> None:
    with tarfile.open(path, "w:gz") as archive:
        for name, data in files.items():
            member = tarfile.TarInfo(name)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
        if link:
            member = tarfile.TarInfo("unsafe-link")
            member.type = tarfile.SYMTYPE
            member.linkname = "../outside"
            archive.addfile(member)


def python_candidate(directory: Path, problem: str = "") -> None:
    directory.mkdir()
    wheel(directory / f"example_pkg-{VERSION}-py3-none-any.whl", problem)
    write_tar(
        directory / f"example_pkg-{VERSION}.tar.gz",
        {
            f"example_pkg-{VERSION}/PKG-INFO": metadata(
                "9.9.9" if problem == "sdist-version" else VERSION
            ),
            f"example_pkg-{VERSION}/example_pkg/__init__.py": b"",
        },
    )


def galaxy_candidate(directory: Path, problem: str = "") -> None:
    directory.mkdir()
    data = b"synthetic collection"
    entries = [
        {"name": ".", "ftype": "dir"},
        {
            "name": "README.md",
            "ftype": "file",
            "chksum_type": "sha256",
            "chksum_sha256": hashlib.sha256(data).hexdigest(),
        },
    ]
    file_manifest = json.dumps({"files": entries}).encode()
    manifest = {
        "collection_info": {
            "namespace": "example",
            "name": "tools",
            "version": "9.9.9" if problem == "version" else VERSION,
        },
        "file_manifest_file": {
            "name": "FILES.json",
            "ftype": "file",
            "chksum_type": "sha256",
            "chksum_sha256": hashlib.sha256(file_manifest).hexdigest(),
        },
    }
    files = {
        "MANIFEST.json": json.dumps(manifest).encode(),
        "FILES.json": file_manifest,
        "README.md": b"modified" if problem == "hash" else data,
    }
    if problem == "extra":
        files["extra.txt"] = b"extra"
    write_tar(
        directory / f"example-tools-{VERSION}.tar.gz", files, link=problem == "link"
    )


def test_python_package_set(tmp_path: Path) -> None:
    directory = tmp_path / "candidate"
    python_candidate(directory)
    plan.seal_candidate(directory, COMMIT, VERSION, PYTHON)
    assert (
        len(
            publish.verify_candidate(
                directory,
                COMMIT,
                VERSION,
                publish.sha256(directory / "release.json"),
                PYTHON,
            )
        )
        == 4
    )


@pytest.mark.parametrize(
    "problem,match",
    [
        ("version", "metadata mismatch"),
        ("sdist-version", "metadata mismatch"),
        ("hash", "RECORD checksum"),
        ("unsafe", "Unsafe package"),
    ],
)
def test_python_rejects_invalid_assets(
    tmp_path: Path, problem: str, match: str
) -> None:
    directory = tmp_path / "candidate"
    python_candidate(directory, problem)
    with pytest.raises(ValueError, match=match):
        plan.seal_candidate(directory, COMMIT, VERSION, PYTHON)


def test_galaxy_package_set(tmp_path: Path) -> None:
    directory = tmp_path / "candidate"
    galaxy_candidate(directory)
    plan.seal_candidate(directory, COMMIT, VERSION, GALAXY)
    assert (
        len(
            publish.verify_candidate(
                directory,
                COMMIT,
                VERSION,
                publish.sha256(directory / "release.json"),
                GALAXY,
            )
        )
        == 3
    )


@pytest.mark.parametrize(
    "problem,match",
    [
        ("version", "metadata mismatch"),
        ("hash", "member checksum"),
        ("extra", "inventory mismatch"),
        ("link", "Unsafe package"),
    ],
)
def test_galaxy_rejects_invalid_assets(
    tmp_path: Path, problem: str, match: str
) -> None:
    directory = tmp_path / "candidate"
    galaxy_candidate(directory, problem)
    with pytest.raises(ValueError, match=match):
        plan.seal_candidate(directory, COMMIT, VERSION, GALAXY)


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


def commit(root: Path) -> str:
    git(root, "add", "-A")
    git(root, "commit", "-m", "test: synthetic adapter metadata")
    return git(root, "rev-parse", "HEAD")


def repo(tmp_path: Path, adapter: dict[str, object]) -> Path:
    root = tmp_path / "repository"
    root.mkdir()
    git(root, "init", "-b", "main")
    git(root, "config", "user.name", "Synthetic Test")
    git(root, "config", "user.email", "test@example.invalid")
    (root / "release-policy.json").write_text(
        json.dumps({"candidate_adapter": adapter})
    )
    return root


def test_seal_built_packages_uses_committed_policy(tmp_path: Path) -> None:
    root = repo(tmp_path, PYTHON)
    (root / "pyproject.toml").write_text(
        f'[project]\nname = "example-pkg"\nversion = "{VERSION}"\n'
    )
    head = commit(root)
    directory = tmp_path / "candidate"
    python_candidate(directory)
    manifest = plan.seal_built_packages(root, head, VERSION, directory)
    assert manifest["commit"] == head
    assert manifest["adapter"] == PYTHON
    assert not git(root, "status", "--porcelain")
    assert not git(root, "tag", "--list")


def test_sealing_rejects_dirty_source(tmp_path: Path) -> None:
    root = repo(tmp_path, PYTHON)
    p = root / "pyproject.toml"
    p.write_text(f'[project]\nname = "example-pkg"\nversion = "{VERSION}"\n')
    head = commit(root)
    p.write_text(p.read_text() + "# uncommitted\n")
    with pytest.raises(ValueError, match="Tracked files changed"):
        plan.seal_built_packages(root, head, VERSION, tmp_path / "candidate")


def test_committed_identity_mismatch(tmp_path: Path) -> None:
    root = repo(tmp_path, PYTHON)
    (root / "pyproject.toml").write_text(
        f'[project]\nname = "another-pkg"\nversion = "{VERSION}"\n'
    )
    head = commit(root)
    with pytest.raises(ValueError, match="identity mismatch"):
        plan.verify_versions(root, head, VERSION)


def test_wxt_authoritative_fields(tmp_path: Path) -> None:
    root = repo(
        tmp_path,
        {"kind": "wxt", "package": "example", "targets": ["chrome", "sources"]},
    )
    (root / "package.json").write_text(
        json.dumps({"name": "Example", "version": VERSION})
    )
    (root / "package-lock.json").write_text(
        json.dumps(
            {
                "name": "Example",
                "version": VERSION,
                "packages": {"": {"name": "Example", "version": VERSION}},
            }
        )
    )
    (root / "manifest.json").write_text(json.dumps({"version": VERSION}))
    (root / "Makefile").write_text("check:\n\ttrue\n")
    head = commit(root)
    fields = plan.verify_versions(root, head, VERSION)
    assert fields["package-lock.json:packages.root.version"] == VERSION
    assert "Makefile:version" not in fields
    (root / "manifest.json").write_text(json.dumps({"version": "9.9.9"}))
    head = commit(root)
    with pytest.raises(ValueError, match=r"manifest.json:version"):
        plan.verify_versions(root, head, VERSION)


def test_galaxy_committed_identity(tmp_path: Path) -> None:
    root = repo(tmp_path, GALAXY)
    (root / "galaxy.yml").write_text(
        f'namespace: "example"\nname: "tools"\nversion: "{VERSION}"\n'
    )
    head = commit(root)
    assert plan.verify_versions(root, head, VERSION)["galaxy.yml:version"] == VERSION
    (root / "galaxy.yml").write_text(
        f'namespace: "other"\nname: "tools"\nversion: "{VERSION}"\n'
    )
    head = commit(root)
    with pytest.raises(ValueError, match="Collection identity mismatch"):
        plan.verify_versions(root, head, VERSION)


@pytest.mark.parametrize(
    "declaration, error",
    [
        ('release = "9.9.9"', "Version mismatch"),
        ("release = read_version()", "nonliteral Sphinx"),
        ('release = "1.2.3"\nrelease = "1.2.3"', "Ambiguous"),
        ("release = 123", "must be a string"),
    ],
)
def test_python_sphinx_version_rejected(
    tmp_path: Path, declaration: str, error: str
) -> None:
    root = repo(tmp_path, PYTHON)
    (root / "pyproject.toml").write_text(
        f'[project]\nname = "example-pkg"\nversion = "{VERSION}"\n'
    )
    conf = root / "docs/sphinx/conf.py"
    conf.parent.mkdir(parents=True)
    conf.write_text(declaration + "\n")
    head = commit(root)
    with pytest.raises(ValueError, match=error):
        plan.verify_versions(root, head, VERSION)


def test_python_sphinx_literal_verified_without_execution(tmp_path: Path) -> None:
    root = repo(tmp_path, PYTHON)
    (root / "pyproject.toml").write_text(
        f'[project]\nname = "example-pkg"\nversion = "{VERSION}"\n'
    )
    conf = root / "docs/sphinx/conf.py"
    conf.parent.mkdir(parents=True)
    conf.write_text(f'raise RuntimeError("must not execute")\nrelease = "{VERSION}"\n')
    head = commit(root)
    assert (
        plan.verify_versions(root, head, VERSION)["docs/sphinx/conf.py:release"]
        == VERSION
    )
