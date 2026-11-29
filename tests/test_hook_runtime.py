# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Regression tests for shared hooks and nested generation."""

import importlib
import json
from pathlib import Path

import pytest
from cookiecutter.main import cookiecutter
from pytest_cookies.plugin import Cookies

HOOKS = (
    Path(__file__).resolve().parents[1]
    / "{{ cookiecutter.project_slug }}"
    / ".cookiecutter_includes"
    / "hooks"
)
NO_SETUP = {
    "add_github_docs": False,
    "add_sphinx_docs": False,
    "_hooks": {
        "post_gen_make_cmds": dict.fromkeys(
            (
                "python-install",
                "venv-create",
                "pip-install",
                "git-init",
                "pre-commit-init",
                "changelog",
                "build-docs",
            ),
            False,
        )
    },
}


def test_two_stage_generation(
    cookies: Cookies, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The generated generator can run its own shared runtime."""
    monkeypatch.delenv("CI", raising=False)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    generator = cookies.bake(
        extra_context={**NO_SETUP, "project_name": "demo-generator"}
    )
    assert generator.exit_code == 0
    assert generator.exception is None
    for kind, expected in (
        ("python", "src"),
        ("ansible", "roles"),
        ("c/c++", "include"),
        ("typescript", "src"),
        ("ros2", "src"),
        ("documentation", "docs"),
        ("cookiecutter", "hooks"),
    ):
        result = Path(
            cookiecutter(
                str(generator.project_path),
                no_input=True,
                output_dir=str(tmp_path / kind.replace("/", "-")),
                extra_context={
                    **NO_SETUP,
                    "project_name": "demo-project",
                    "template_type": kind,
                    "changelog": "antsibull" if kind == "ansible" else "none",
                },
            )
        )
        assert (result / expected).is_dir()
        assert (result / "README.md").is_file()
        assert not (result / ".git").exists()
        assert not (result / ".venv").exists()
        if kind == "ansible":
            assert (result / "changelogs/fragments").is_dir()
    assert not (home / ".config/nutri-matic").exists()


def test_documentation_generation_isolated(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Generate two local documentation templates and preserve existing content."""
    monkeypatch.syspath_prepend(str(HOOKS))
    module = importlib.import_module("post_gen_logic.docs")
    source = tmp_path / "source"
    source.mkdir()
    (source / "cookiecutter.json").write_text(
        json.dumps({"project_name": "demo", "_is_sub_template": True}),
        encoding="utf-8",
    )
    nested = source / "{{ cookiecutter.project_name }}"
    nested.mkdir()
    (nested / "README.md").write_text(
        "# {{ cookiecutter.project_name }}\n", encoding="utf-8"
    )
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.chdir(project)
    context = {
        "project_name": "demo",
        "add_github_docs": True,
        "add_sphinx_docs": True,
    }
    sources = dict.fromkeys(("github", "sphinx"), str(source))
    module.generate_docs_templates(context, template_sources=sources)
    for folder in ("jekyll", "sphinx"):
        readme = project / "docs" / folder / "README.md"
        assert readme.read_text(encoding="utf-8") == "# demo\n"
        readme.write_text("Existing documentation\n", encoding="utf-8")
    module.generate_docs_templates(context, template_sources=sources)
    for folder in ("jekyll", "sphinx"):
        assert (project / "docs" / folder / "README.md").read_text(
            encoding="utf-8"
        ) == "Existing documentation\n"
    assert not list((project / "docs").glob(".cookiecutter-docs-*"))
