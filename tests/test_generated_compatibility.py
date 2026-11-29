# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Protect the generator's public Makefile interface across template types."""

import json
import subprocess
import tomllib
from pathlib import Path
from typing import Any

import pytest
from pytest_cookies.plugin import Cookies

REQUIRED_TARGETS = (
    "python-install",
    "project-upgrade",
    "black-formatter-check",
    "dependency-check",
    "security",
    "render-cookiecutter",
    "djlint-lint-check",
    "ruff-lint-check",
    "toml-lint-check",
    "yaml-lint-check",
    "lint-check",
    "lint-fix",
    "list-folders",
    "jinja2-lint-check",
    "spellcheck",
    "typecheck",
    "test",
    "changelog",
    "pre-commit-init",
    "pre-commit",
    "pre-release",
    "all",
    "help",
    "version",
)


@pytest.mark.parametrize(
    "context",
    [
        {},
        {"template_type": "ansible", "changelog": "antsibull"},
        {"template_type": "cookiecutter", "changelog": "git-cliff"},
        {"template_type": "documentation", "changelog": "none"},
        {"add_github_docs": False, "add_sphinx_docs": False},
        {"add_github_docs": False, "add_sphinx_docs": True},
        {"add_github_docs": True, "add_sphinx_docs": True},
    ],
)
def test_generated_makefile_compatibility(
    cookies: Cookies,
    monkeypatch: pytest.MonkeyPatch,
    context: dict[str, Any],
) -> None:
    """Render the registry without dropping established CI and hook targets."""
    monkeypatch.setenv("CI", "true")
    result = cookies.bake(extra_context=context)
    assert result.exit_code == 0
    assert result.exception is None
    root = result.project_path
    text = (root / "Makefile").read_text(encoding="utf-8")

    # The CI hook deliberately skips nested documentation generation. Provide
    # minimal local Make targets for dry-run recursion, not real doc builds.
    for name in ("jekyll", "sphinx"):
        folder = root / "docs" / name
        folder.mkdir(parents=True, exist_ok=True)
        makefile = folder / "Makefile"
        if not makefile.exists():
            makefile.write_text(
                ".PHONY: all run clean ruby-install\n"
                "all run clean ruby-install:\n\t@true\n",
                encoding="utf-8",
            )

    targets = list(REQUIRED_TARGETS)
    if context.get("add_github_docs", True):
        targets.extend(("readme", "jekyll", "jekyll-serve", "build-docs"))
    elif context.get("add_sphinx_docs", False):
        targets.extend(("sphinx", "build-docs"))

    for target in targets:
        assert f"{target}:" in text
        completed = subprocess.run(
            ["make", "-n", "ACTIVATE=true", target],
            cwd=root,
            check=False,
            capture_output=True,
            text=True,
        )
        assert completed.returncode == 0, (target, completed.stdout, completed.stderr)
        assert not completed.stderr
        if target == "lint-check":
            for command in ("djlint", "-m ruff check", "tomllint", "-m yamllint"):
                assert command in completed.stdout
            assert completed.stdout.count(f'cookiecutter "{root}" --no-input') == 1
        if target == "security":
            assert "pip-audit" in completed.stdout
            assert "-m bandit" in completed.stdout
        if target == "lint-fix":
            assert "-m ruff check --config pyproject.toml --fix" in completed.stdout
            assert "--reformat" not in completed.stdout
        if target == "jinja2-lint-check":
            assert "StrictEnvironment" in completed.stdout
        if target == "project-upgrade":
            assert "--merge-now false --push-template-branch-changes false" in (
                completed.stdout
            )
        if target == "python-install":
            assert "-m venv" in completed.stdout
            assert "pip install" in completed.stdout

    folders = subprocess.run(
        ["make", "list-folders"], cwd=root, check=True, capture_output=True, text=True
    )
    assert str(root / "tests") in folders.stdout
    assert ".DEFAULT_GOAL := all" in text
    # The generated *template repository* has its own Git-Cliff history.
    # Its eventual Ansible collection may use Antsibull independently.
    assert "antsibull-changelog release" not in text
    tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    json.loads((root / "cookiecutter.json").read_text(encoding="utf-8"))

    source = (
        Path(__file__).resolve().parents[1]
        / "{{ cookiecutter.project_slug }}"
        / ".cookiecutter_includes/registry/engines/gcc/_config.j2"
    )
    copied = root / ".cookiecutter_includes/registry/engines/gcc/_config.j2"
    assert copied.read_bytes() == source.read_bytes()
