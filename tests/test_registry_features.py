# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Check the opt-in registry toolchain and generated command contracts."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from pytest_cookies.plugin import Cookies

ALL_TOOLS = {
    "__gcc": dict.fromkeys(
        ("cmake", "cppcheck", "clang_format", "ctest", "gdb", "cpack"), True
    ),
    "__tools": {"docker": True, "podman": True},
    "__rust": {"built_in": True},
    "__ruby": dict.fromkeys(("bundler", "rake", "rspec", "rubocop"), True),
    "__typescript": dict.fromkeys(
        ("npm", "eslint", "prettier", "vitest", "storybook", "tsc", "typedoc"), True
    ),
    "__ansible": dict.fromkeys(("galaxy", "lint", "molecule"), True),
    "_ros2": dict.fromkeys(("ament_lint_common", "bloom", "colcon", "rosdep"), True),
    "__python": {"build": True, "tox": True, "twine": True, "jinja2_cli": True},
}

# Expected recipe substrings. Every command is a dry run; no external tool
# installation, deployment, publishing or destructive cleanup is performed.
COMMANDS = {
    "cmake-build": "cmake --build build --parallel",
    "ctest-run": "ctest --test-dir build --output-on-failure",
    "cppcheck-check": "cppcheck --enable=all --error-exitcode=1",
    "docker-build": "docker build -t",
    "docker-run": "docker run --rm -it",
    "docker-scan": "docker scout cves",
    "hadolint": "docker run --rm -i hadolint/hadolint",
    "podman-build": "podman build -t",
    "cargo-build": "cargo build --release",
    "clippy": "cargo clippy -- -D warnings",
    "cargo-test": "cargo test",
    "cargo-publish": "cargo publish --dry-run",
    "bundler-install": "bundle config set --local path",
    "rspec-test": "bundle exec rspec --format documentation",
    "rubocop-lint": "bundle exec rubocop",
    "npm-install": "npm install",
    "tsc-check": "npx --no-install tsc --noEmit --project tsconfig.json",
    "typedoc-build": "npx --no-install typedoc --out",
    "vitest-run": "npx --no-install vitest run",
    "galaxy-init": "ansible-galaxy collection init",
    "galaxy-build": "ansible-galaxy collection build --force",
    "galaxy-publish": "ansible-galaxy collection publish",
    "ansible-lint": "ansible-lint .",
    "molecule-test": "molecule test --all",
    "colcon-build": "colcon build --symlink-install",
    "colcon-test": "colcon test",
    "rosdep-install": "rosdep install --from-paths src",
    "bloom-release": "bloom-release --rosdistro",
    "ament-lint-check": "colcon test",
    "build": "-m build",
    "tox-run": "-m tox",
    "twine-publish": "-m twine upload",
    "jinja-lint-check": "StrictEnvironment",
}


def dry_run(root: Path, target: str) -> str:
    """Resolve an explicit target without running its tools."""
    result = subprocess.run(
        [
            "make",
            "-n",
            "ACTIVATE=true",
            "GALAXY_COLLECTION=example.demo",
            "GALAXY_ARTIFACT=example-demo-1.0.0.tar.gz",
            target,
        ],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, (target, result.stderr)
    assert not result.stderr
    return result.stdout


def test_all_opt_in_tools(cookies: Cookies, monkeypatch: pytest.MonkeyPatch) -> None:
    """Activate every supported module together and verify its recipe."""
    monkeypatch.setenv("CI", "true")
    result = cookies.bake(extra_context=ALL_TOOLS)
    assert result.exit_code == 0
    assert result.exception is None
    root = result.project_path
    for target, expected in COMMANDS.items():
        assert expected in dry_run(root, target), target

    commands = dry_run(root, "cmake-build")
    assert commands.index("cmake -S . -B build") < commands.index("cmake --build")
    tests = dry_run(root, "test-run")
    assert "cargo test" in tests and "rspec" in tests
    assert "docker run" not in tests and "molecule test" not in tests
    lint = dry_run(root, "lint-check")
    assert "cargo clippy" in lint and "rubocop -A" not in lint
    for aggregate in ("test-run", "lint-check", "format-check"):
        commands = dry_run(root, aggregate)
        assert "system prune" not in commands
        assert "collection publish" not in commands
        assert "twine upload" not in commands

    # Execute only the local, read-only Jinja parser, not the enabled tools.
    subprocess.run(
        ["make", "jinja-lint-check", f"PYTHON={sys.executable}"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )


def test_default_tools_remain_opt_in(
    cookies: Cookies, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Do not introduce new tool requirements into existing projects."""
    monkeypatch.setenv("CI", "true")
    result = cookies.bake()
    assert result.exit_code == 0
    root = result.project_path
    makefile = (root / "Makefile").read_text(encoding="utf-8")
    for target in (
        "cmake-build",
        "docker-build",
        "podman-build",
        "cargo-build",
        "npm-install",
        "galaxy-build",
        "colcon-build",
        "bundler-install",
    ):
        assert f"\n{target}:" not in makefile
    # Keep the legacy import contract for the existing child template Makefiles.
    assert (root / ".cookiecutter_includes/make/__init__.j2").is_file()
    data = json.loads((root / "cookiecutter.json").read_text(encoding="utf-8"))
    assert data["__gcc"]["cmake"] is False
    assert data["__tools"]["docker"] is False


def test_non_ci_initialization(
    cookies: Cookies, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Exercise local hooks without network, installations or Git writes."""
    monkeypatch.delenv("CI", raising=False)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    result = cookies.bake(
        extra_context={
            "description": 'Example "quoted" project with a backslash \\',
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
    )
    assert result.exit_code == 0
    assert result.exception is None
    assert (result.project_path / "changelogs/releases").is_dir()
    assert not (result.project_path / ".git").exists()
    assert not (result.project_path / ".venv").exists()
