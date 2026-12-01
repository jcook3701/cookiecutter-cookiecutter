# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Exercise the actual version tool in synthetic local repositories."""

import importlib
import json
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest

from starter_fixture import bake_generator

ROOT = Path(__file__).resolve().parents[1]
CURRENT = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
sys.path.insert(0, str(ROOT / "scripts"))
tool: Any = importlib.import_module("release_prepare")


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


@pytest.fixture
def fixture(tmp_path: Path) -> tuple[Path, str]:
    root = tmp_path / "fixture"
    root.mkdir()
    git(root, "init", "-b", "feat-001")
    git(root, "config", "user.name", "Synthetic Test")
    git(root, "config", "user.email", "test@example.invalid")
    # Use the existing real generator version configuration, not a mock.
    for name in (
        "pyproject.toml",
        "Makefile",
        "docs/cookiecutter_input.json",
        "docs/jekyll/Makefile",
        "docs/jekyll/_config.yml",
        "cookiecutter.json",
    ):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((ROOT / name).read_bytes())
    git(root, "add", "-A")
    git(root, "commit", "-m", "chore: synthetic published baseline")
    base = git(root, "rev-parse", "HEAD")
    git(root, "commit", "--allow-empty", "-m", "feat: new capability")
    return root, base


def test_prepare_actual_version_patch(
    fixture: tuple[Path, str], tmp_path: Path
) -> None:
    root, base = fixture
    current = CURRENT
    output = tmp_path / "prepared"
    before = git(root, "rev-parse", "HEAD")
    result = tool.prepare(root, base, current, current, output)
    major, minor, _ = map(int, current.split("."))
    assert result["proposed_version"] == f"{major}.{minor + 1}.0"
    assert git(root, "rev-parse", "HEAD") == before
    assert not git(root, "status", "--porcelain")
    assert not git(root, "tag", "--list")
    assert "new capability" in (output / "release-notes.md").read_text()
    assert json.loads((output / "plan.json").read_text()) == result
    git(root, "apply", str(output / "version.patch"))
    assert set(git(root, "diff", "--name-only").splitlines()) == {
        "pyproject.toml",
        "Makefile",
        "docs/cookiecutter_input.json",
        "docs/jekyll/Makefile",
        "docs/jekyll/_config.yml",
    }
    assert 'version: "9.1.6"' in (root / "docs/jekyll/_config.yml").read_text()
    assert (root / "cookiecutter.json").read_bytes() == (
        ROOT / "cookiecutter.json"
    ).read_bytes()


def test_dirty_checkout_rejected(fixture: tuple[Path, str], tmp_path: Path) -> None:
    root, base = fixture
    (root / "untracked.txt").write_text("preserve")
    with pytest.raises(ValueError, match="clean feature"):
        tool.prepare(root, base, CURRENT, CURRENT, tmp_path / "out")


def test_production_checkout_rejected(
    fixture: tuple[Path, str], tmp_path: Path
) -> None:
    root, base = fixture
    git(root, "switch", "-c", "main")
    with pytest.raises(ValueError, match="numbered feature"):
        tool.prepare(root, base, CURRENT, CURRENT, tmp_path / "out")


def test_output_inside_repository_rejected(fixture: tuple[Path, str]) -> None:
    root, base = fixture
    with pytest.raises(ValueError, match="outside"):
        tool.prepare(root, base, CURRENT, CURRENT, root / "out")


def test_unsafe_bump_config_rejected(fixture: tuple[Path, str], tmp_path: Path) -> None:
    root, base = fixture
    p = root / "pyproject.toml"
    p.write_text(p.read_text().replace("commit = false", "commit = true"))
    git(root, "add", "pyproject.toml")
    git(root, "commit", "-m", "chore: synthetic unsafe config")
    with pytest.raises(ValueError, match="Unsafe"):
        tool.prepare(root, base, CURRENT, CURRENT, tmp_path / "out")
    assert not git(root, "status", "--porcelain")


def test_generator_contains_preparation_helper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CI", "true")
    generator = bake_generator(tmp_path / "generator")
    assert (generator / "scripts/release_prepare.py").is_file()
    assert "release-prepare:" in (generator / "Makefile").read_text()
    assert (generator / "scripts/release_prepare.py").read_text().split(
        '"""Prepare a reviewed', 1
    )[1] == (ROOT / "scripts/release_prepare.py").read_text().split(
        '"""Prepare a reviewed', 1
    )[
        1
    ]


def test_python_adapter_prepares_sphinx_release(
    fixture: tuple[Path, str], tmp_path: Path
) -> None:
    """The actual bump tool must update the independent Sphinx release."""
    root, _ = fixture
    current = CURRENT
    config = root / "pyproject.toml"
    text = config.read_text()
    marker = "[[tool.bumpversion.files]]"
    assert marker in text
    text = text.replace(
        marker,
        """[[tool.bumpversion.files]]
filename = "docs/sphinx/conf.py"
search = 'release = "{current_version}"'
replace = 'release = "{new_version}"'
""" + marker,
        1,
    )
    config.write_text(text)
    name = tomllib.loads(text)["project"]["name"].replace("-", "_")
    (root / "release-policy.json").write_text(
        json.dumps({"candidate_adapter": {"kind": "python", "package": name}})
    )
    conf = root / "docs/sphinx/conf.py"
    conf.parent.mkdir(parents=True)
    conf.write_text(f'release = "{current}"\n')
    git(root, "add", "-A")
    git(root, "commit", "-m", "chore: synthetic Python baseline")
    base = git(root, "rev-parse", "HEAD")
    git(root, "commit", "--allow-empty", "-m", "fix: synthetic package fix")
    out = tmp_path / "prepared-python"
    result = tool.prepare(root, base, current, current, out)
    assert "docs/sphinx/conf.py:release" in result["version_files"]
    assert not git(root, "status", "--porcelain")
    git(root, "apply", str(out / "version.patch"))
    assert conf.read_text() == f'release = "{result["proposed_version"]}"\n'
